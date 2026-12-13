"""Run the complete trusted pytest suite with v1 I/O diagnostics and fresh outputs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import time
from xml.etree import ElementTree as ET

import pytest

from lol_analytics.training_v2.auditing import PathAudit
from lol_analytics.training_v2.governance import load_bundle
from lol_analytics.training_v2.integrity import code_fingerprints
from lol_analytics.training_v2.streaming import atomic_json, output_path


class AuditProgress:
    def __init__(self, output: Path, control: Path) -> None:
        self.output, self.control = output, control
        self.completed = 0

    def pytest_collection_finish(self, session):
        atomic_json(self.output / "progress.json", dict(collected=len(session.items), completed=0))

    def pytest_runtest_setup(self, item):
        if self.control.exists():
            request = json.loads(self.control.read_text(encoding="utf-8-sig"))
            if request.get("requested_action") == "checkpoint_and_stop":
                pytest.exit("Resource supervisor requested audit stop", returncode=86)

    def pytest_runtest_teardown(self, item):
        self.completed += 1


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--control", required=True)
    args = parser.parse_args()
    output, control = output_path(args.output), output_path(args.control)
    output.mkdir(parents=True, exist_ok=True)
    temporary = output / "pytest-temp"
    if temporary.exists():
        raise FileExistsError("Audit requires a fresh pytest temporary directory")
    load_bundle()
    code_at_start = code_fingerprints()
    guard = PathAudit()
    guard.install()
    started = time.perf_counter()
    code = int(pytest.main([
        "tests", "-q", "--tb=short", "--basetemp", str(temporary),
        "-o", "cache_dir=" + str(output / "pytest-cache"),
        "--junitxml", str(output / "junit.xml"),
    ], plugins=[AuditProgress(output, control)]))
    cases = []
    if (output / "junit.xml").exists():
        cases = list(ET.parse(output / "junit.xml").iter("testcase"))
    result = dict(
        status="passed" if code == 0 and guard.violation_count == 0 and code_fingerprints() == code_at_start else "failed",
        pytest_exit_code=code, test_count=len(cases),
        test_cases=[case.attrib["name"] for case in cases],
        duration_seconds=time.perf_counter()-started, io_audit=guard.report(),
        synthetic_tests_only=True, real_data_access_admitted=False, raw_v1_holdout_opened=False,
        note="Existing model tests fit synthetic fixtures only; no real-data training or holdout release was performed.",
        code_fingerprints=code_at_start,
        code_unchanged_during_tests=code_fingerprints() == code_at_start,
    )
    atomic_json(output / "audit-report.json", result)
    print(json.dumps({key: result[key] for key in ("status", "test_count", "pytest_exit_code")}))
    if result["status"] != "passed":
        raise SystemExit(code or 1)


if __name__ == "__main__":
    main()
