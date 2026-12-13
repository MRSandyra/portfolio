"""Diagnostic I/O guards for trusted test runs, not an OS security sandbox."""

from __future__ import annotations

import functools
import json
import os
from pathlib import Path
import sys
from typing import Any

from .governance import PROJECT_ROOT


def normalized_path(value: Any) -> str | None:
    if not isinstance(value, (str, bytes, os.PathLike)):
        return None
    return os.path.normcase(os.path.realpath(os.fsdecode(value)))


class PathAudit:
    def __init__(self) -> None:
        baseline = json.loads((PROJECT_ROOT / "data/manifests/v2/baseline-inventory.json").read_text(encoding="utf-8-sig"))
        self.raw_root = normalized_path(PROJECT_ROOT / "data/raw")
        records = baseline["repository"]["tracked_files"] + baseline["v1"]["artifact_checks"]
        self.protected = {normalized_path(PROJECT_ROOT / record["path"]) for record in records}
        self.violations: list[dict[str, str]] = []
        self.violation_count = 0
        self.read_checks = 0
        self.write_checks = 0
        self._originals: list[tuple[Any, str, Any]] = []

    def _deny(self, operation: str, path: str, reason: str) -> None:
        self.violation_count += 1
        if len(self.violations) < 20:
            self.violations.append(dict(operation=operation, path=path, reason=reason))
        raise PermissionError("Audit refused " + reason + ": " + path)

    def check_read(self, value: Any, operation: str = "read") -> None:
        if isinstance(value, (list, tuple)):
            for item in value:
                self.check_read(item, operation)
            return
        path = normalized_path(value)
        if path is None:
            return
        self.read_checks += 1
        if path == self.raw_root or path.startswith(self.raw_root + os.sep):
            self._deny(operation, path, "raw v1 access")

    def check_write(self, value: Any, operation: str = "write") -> None:
        path = normalized_path(value)
        if path is None:
            return
        self.write_checks += 1
        if path in self.protected:
            self._deny(operation, path, "protected v1 mutation")
        if path == self.raw_root or path.startswith(self.raw_root + os.sep):
            self._deny(operation, path, "raw v1 mutation")

    def hook(self, event: str, args: tuple[Any, ...]) -> None:
        if event == "open":
            path, mode, flags = args
            self.check_read(path, "python.open")
            writing = isinstance(mode, str) and any(char in mode for char in "wax+")
            writing = writing or isinstance(flags, int) and bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC))
            if writing:
                self.check_write(path, "python.open")
        elif event in ("os.remove", "os.rmdir", "os.mkdir"):
            self.check_write(args[0], event)
        elif event in ("os.rename", "os.link", "os.symlink"):
            self.check_write(args[0], event)
            self.check_write(args[1], event)

    def install(self) -> None:
        # CPython hooks are deliberately kept until this dedicated audit process exits.
        sys.addaudithook(self.hook)
        import pandas as pd
        import pyarrow.parquet as pq
        import pyarrow.dataset as ds

        def wrap(module: Any, name: str, keyword: str) -> None:
            original = getattr(module, name)

            @functools.wraps(original)
            def checked(*args: Any, **kwargs: Any) -> Any:
                self.check_read(args[0] if args else kwargs.get(keyword), module.__name__ + "." + name)
                return original(*args, **kwargs)

            self._originals.append((module, name, original))
            setattr(module, name, checked)

        for module, name, keyword in (
            (pd, "read_parquet", "path"), (pd, "read_csv", "filepath_or_buffer"),
            (pd, "read_json", "path_or_buf"), (pq, "read_table", "source"),
            (pq, "read_pandas", "source"), (ds, "dataset", "source"),
        ):
            wrap(module, name, keyword)
        original_init = pq.ParquetFile.__init__

        @functools.wraps(original_init)
        def checked_init(instance: Any, source: Any, *args: Any, **kwargs: Any) -> None:
            self.check_read(source, "pyarrow.parquet.ParquetFile")
            original_init(instance, source, *args, **kwargs)

        self._originals.append((pq.ParquetFile, "__init__", original_init))
        pq.ParquetFile.__init__ = checked_init

    def report(self) -> dict[str, Any]:
        return dict(
            violation_count=self.violation_count, violations=self.violations,
            python_and_reader_read_checks=self.read_checks, write_checks=self.write_checks,
            scope="CPython audit events plus common pandas/Arrow reader wrappers in the pytest parent process",
            limitation="Not an OS sandbox; arbitrary native access and child-process hooks are not fully observed. Children in these tests run fixed synthetic code and remain in the memory Job Object.",
        )
