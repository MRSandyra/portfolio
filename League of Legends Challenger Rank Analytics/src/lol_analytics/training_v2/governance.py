"""Verify the frozen protocol and authorize a source before touching its bytes."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_KEY = "synthetic_integrity_fixture_v1"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def project_path(relative: str) -> Path:
    path = (PROJECT_ROOT / relative).resolve()
    if not path.is_relative_to(PROJECT_ROOT) or path.is_relative_to(PROJECT_ROOT / "data/raw"):
        raise PermissionError("V2 preparation refuses external and raw-data paths")
    return path


def load_bundle() -> dict[str, Any]:
    freeze_path = project_path("data/manifests/v2/protocol-freeze.json")
    freeze = json.loads(freeze_path.read_text(encoding="utf-8-sig"))
    for binding in freeze["files"] + freeze["evidence_bindings"]:
        if sha256_file(project_path(binding["path"])) != binding["sha256"]:
            raise ValueError(f"Frozen protocol evidence changed: {binding['path']}")
    base = "data/manifests/v2/"
    return {
        "freeze": freeze,
        "freeze_sha256": sha256_file(freeze_path),
        "protocol": json.loads(project_path(base + "experiment-protocol.json").read_text(encoding="utf-8-sig")),
        "admission": json.loads(project_path(base + "source-admission-policy.json").read_text(encoding="utf-8-sig")),
        "contract": json.loads(project_path("data/contracts/model-input-v2.json").read_text(encoding="utf-8-sig")),
    }


@dataclass(frozen=True)
class FixtureSource:
    path: Path
    sha256: str
    revision: str
    cohort_key: str
    coverage_complete: bool = True
    synthetic_only: bool = True
    authorized_ids: tuple[str, ...] = ()


def authorize_source(path: str | Path, cohort_key: str, bundle: dict[str, Any], *, source_manifest: str | Path | None = None) -> FixtureSource:
    """Accept the fixture or a separately enrolled, checksum-bound development source."""
    policy = bundle["admission"]
    if cohort_key in policy["excluded_v1_cohort_keys"]:
        raise PermissionError("V1 development, diagnostic and holdout cohorts remain excluded")
    if cohort_key != FIXTURE_KEY:
        if source_manifest is not None:
            from .enrollment import authorize_profile_source
            return authorize_profile_source(path, source_manifest, cohort_key, bundle)
        raise PermissionError("No real v2 cohort enrolled; rejected before source lookup or loading")
    fixture = policy["synthetic_fixture"]
    if "pipeline_integrity_test" not in fixture["allowed_operations"]:
        raise PermissionError("Fixture pipeline operation is not permitted")
    expected = project_path(fixture["path"])
    # Check the requested lexical path before resolving it, let alone opening it.
    if Path(path).absolute() != expected:
        raise PermissionError("Fixture mode only accepts the registered sample path")
    expected_hash = next(
        item["sha256"] for item in bundle["freeze"]["evidence_bindings"]
        if item["path"] == fixture["path"]
    )
    if sha256_file(expected) != expected_hash:
        raise ValueError("Registered fixture checksum changed")
    return FixtureSource(expected, expected_hash, "fixture-sha256:" + expected_hash, cohort_key)


def implementation_bindings() -> dict[str, str]:
    base = Path(__file__).parent
    return {path.name: sha256_file(path) for path in sorted(base.glob("*.py"))}
