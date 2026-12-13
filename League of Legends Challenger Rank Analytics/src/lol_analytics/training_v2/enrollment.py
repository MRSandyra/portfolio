"""Separate, immutable enrollment of unseen source IDs and development operations."""
from __future__ import annotations

from collections import Counter, defaultdict
import datetime
import json
from pathlib import Path
from typing import Any

from .governance import PROJECT_ROOT, load_bundle, project_path, sha256_file
from .source_index import record
from .streaming import atomic_json

COHORT_KEY = "historical_asia_unseen_v2"
OPERATIONS = {"run_pipeline", "profile_development", "fit_profile_baseline", "stage9_development"}
METADATA_COLUMNS = {"matchId", "gameStartTimestamp", "gameDuration", "gameVersion", "region", "platformId", "queueId", "mapId", "gameMode"}


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def check_binding(binding: dict) -> Path:
    path = project_path(binding["path"])
    if sha256_file(path) != binding["sha256"]:
        raise ValueError("Enrollment evidence checksum changed: " + binding["path"])
    return path


def temporal_memberships(rows: list[dict], protocol: dict) -> tuple[list[dict], dict]:
    if any(set(row) - METADATA_COLUMNS for row in rows):
        raise ValueError("Only outcome-free metadata may define membership")
    if any(not isinstance(row.get("matchId"), str) or not row["matchId"].strip() for row in rows):
        raise ValueError("Missing or invalid match identity")
    ordered = sorted(rows, key=lambda x: (x["gameStartTimestamp"], x["matchId"]))
    if len(ordered) < 3 or len({r["matchId"] for r in ordered}) != len(ordered):
        raise ValueError("Insufficient or duplicate cohort identities")
    for row in ordered:
        timestamp = row["gameStartTimestamp"]
        if not isinstance(timestamp, int) or isinstance(timestamp, bool) or not 10**12 <= timestamp <= 10**13 - 1:
            raise ValueError("Invalid metadata timestamp")
    ratios = protocol["split"]["percentages"]
    validation = ordered[len(ordered) * ratios["train"] // 100]["gameStartTimestamp"]
    holdout = ordered[len(ordered) * (ratios["train"] + ratios["validation"]) // 100]["gameStartTimestamp"]
    members = [dict(row, split="train" if row["gameStartTimestamp"] < validation else "validation" if row["gameStartTimestamp"] < holdout else "holdout") for row in ordered]
    counts = Counter(row["split"] for row in members)
    if set(counts) != {"train", "validation", "holdout"}:
        raise ValueError("Timestamp ties leave an empty partition")
    return members, {"validation_boundary_ms": validation, "holdout_boundary_ms": holdout, "counts": dict(counts)}


def build_enrollment(index_path: str | Path, manifest_path: str | Path) -> dict:
    import pandas as pd
    import pyarrow.parquet as pq

    bundle = load_bundle()
    index_path = project_path(str(Path(index_path).resolve().relative_to(PROJECT_ROOT)))
    index = read_json(index_path)
    if index["protocol_freeze_sha256"] != bundle["freeze_sha256"]:
        raise ValueError("Index protocol identity changed")
    source = index["event_source"]
    candidate = next(x for x in bundle["admission"]["candidate_sources"] if x["role"] == "historical_expansion_candidate_only")
    if source["dataset"] != candidate["dataset"] or source["revision"] != candidate["revision"] or source["upstream_split"] not in candidate["candidate_splits"]:
        raise PermissionError("Index does not describe a registered candidate")
    meta_path = check_binding(index["companion"])
    frozen_metadata = read_json(project_path("data/manifests/v2/source-metadata-evidence.json"))
    expected = next(x for x in frozen_metadata["companion_metadata"]["metadata_files"] if x["path"] == "matches/region_asia-00000.parquet")
    if sha256_file(meta_path) != expected["lfs_sha256"]:
        raise ValueError("Companion metadata is not the frozen candidate")
    with pq.ParquetFile(meta_path) as parquet:
        columns = [x for x in parquet.schema_arrow.names if x in METADATA_COLUMNS]
        metadata = parquet.read(columns=columns, use_threads=False).to_pylist()
    if len({r["matchId"] for r in metadata}) != len(metadata):
        raise ValueError("Duplicate companion identity")
    by_id = {r["matchId"]: r for r in metadata}
    identity_path = project_path("artifacts/shift-validation-2000/cross_region_predictions_10m.csv")
    excluded = set(pd.read_csv(identity_path, usecols=["matchId"])["matchId"])
    asia = read_json(project_path("data/manifests/asia-train-105.json"))
    if len(excluded) != asia["matches"] or asia["horizon_coverage"]["10m"]["eligible_matches"] != asia["matches"] or not excluded <= by_id.keys():
        raise ValueError("Incomplete v1 Asia diagnostic identity evidence")
    indexes = [read_json(check_binding(binding)) for binding in index["shard_indexes"]]
    row_counts = Counter()
    locations = defaultdict(list)
    groups = {}
    for shard_index, shard in enumerate(indexes):
        for group in shard["row_groups"]:
            key = (shard_index, group["row_group"])
            identities = set(group["identities"])
            groups[key] = identities
            row_counts.update(group["identities"])
            for identity in identities:
                locations[identity].append(key)
    candidate_ids = set(row_counts) & by_id.keys() - excluded
    rows = [by_id[identity] for identity in candidate_ids]
    if any(r["region"] != "asia" or r["matchId"].split("_", 1)[0] not in {"KR", "JP1"} for r in rows):
        raise ValueError("Unverified identity namespace")
    separation = []
    for name in ["americas-2000.json", "americas-test-105.json", "europe-test-300.json"]:
        other = read_json(project_path("data/manifests/" + name))
        passed = not ({"KR", "JP1"} & set(other["platform_distribution"]))
        separation.append({"manifest": "data/manifests/" + name, "method": "Riot platform namespace", "passed": passed})
    holdout = read_json(project_path("data/manifests/europe-future-500.json"))["holdout"]
    boundary = int(datetime.datetime.fromisoformat(holdout["time_range_utc"]["start"]).timestamp() * 1000)
    separation.append({"manifest": "data/manifests/europe-future-500.json", "method": "All candidate starts precede registered v1 holdout interval", "passed": all(r["gameStartTimestamp"] < boundary for r in rows)})
    if not all(x["passed"] for x in separation):
        raise PermissionError("V1 identity separation could not be established")
    members, boundaries = temporal_memberships(rows, bundle["protocol"])
    train = {r["matchId"] for r in members if r["split"] == "train"}
    validation = {r["matchId"] for r in members if r["split"] == "validation"}
    development = train | validation
    safe = {identity for identity in development if all(groups[key] <= development for key in locations[identity])}
    ordered_train = [r["matchId"] for r in members if r["matchId"] in train & safe]
    ordered_validation = [r["matchId"] for r in members if r["matchId"] in validation & safe]
    if len(ordered_train) < 350 or len(ordered_validation) < 100:
        raise ValueError("Insufficient complete development-only row groups for the preregistered profile")
    selected = set(ordered_train[:350] + ordered_validation[:100])
    plan = []
    for shard_index, shard in enumerate(indexes):
        wanted = [g["row_group"] for g in shard["row_groups"] if set(g["identities"]) & selected]
        if wanted:
            if any(not groups[(shard_index, group)] <= development for group in wanted):
                raise PermissionError("Profile plan would decode non-development payloads")
            plan.append({"shard_index": index["shard_indexes"][shard_index], "row_groups": wanted})
    stage9_plan = []
    for shard_index, shard in enumerate(indexes):
        wanted = [g["row_group"] for g in shard["row_groups"] if set(g["identities"]) & safe]
        if wanted:
            stage9_plan.append({"shard_index": index["shard_indexes"][shard_index], "row_groups": wanted})
    evidence = [record(index_path), index["companion"], index["hub_metadata"], index["source_tree"], record(identity_path)] + index["shard_indexes"]
    result = {"schema_version": 1, "status": "enrolled", "cohort_key": COHORT_KEY, "protocol_freeze_sha256": bundle["freeze_sha256"], "event_source": source, "source_index": record(index_path), "evidence_bindings": evidence, "members": members, "temporal_split": boundaries, "excluded_v1_asia_ids": sorted(excluded), "v1_separation": separation, "allowed_operations": sorted(OPERATIONS), "profile": {"ids": sorted(selected), "train_count": 350, "validation_count": 100, "expected_rows": {identity: row_counts[identity] for identity in sorted(selected)}, "plan": plan, "baseline_C": 1.0, "holdout_labels_authorized": False}, "population_verification": {"missing_columns": [x for x in ("queueId", "mapId", "gameMode") if x not in columns], "claim": "Source identified through Challenger players; exact per-match queue/map/mode not independently verified where absent; no fabricated values"}, "source_metadata_ids_without_event_coverage": len(by_id.keys() - set(row_counts)), "event_ids_without_companion_metadata": len(set(row_counts) - by_id.keys()), "created_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "raw_v1_holdout_opened": False}
    result["stage9_development"] = {"ids": sorted(safe), "expected_rows": {identity: row_counts[identity] for identity in sorted(safe)}, "plan": stage9_plan, "train_count": len(train & safe), "validation_count": len(validation & safe), "boundary_excluded_ids": sorted(development - safe), "boundary_exclusion_reason": "Complete payload coverage cannot be decoded without also decoding an unregistered or holdout identity in a shared Parquet row group", "holdout_labels_authorized": False}
    target = project_path(str(Path(manifest_path).resolve().relative_to(PROJECT_ROOT)))
    allowed = (PROJECT_ROOT / "data/manifests/v2/enrollments").resolve()
    if not target.is_relative_to(allowed) or target.exists() or target.with_suffix(".sha256").exists():
        raise PermissionError("Enrollment requires a fresh manifest under v2/enrollments")
    target.parent.mkdir(exist_ok=True)
    atomic_json(target, result)
    target.with_suffix(".sha256").write_text(sha256_file(target) + "\n", encoding="ascii")
    verify_enrollment(target, COHORT_KEY, "profile_development")
    return result


def verify_enrollment(path: str | Path, cohort_key: str, operation: str, bundle: dict | None = None) -> dict:
    bundle = bundle or load_bundle()
    if cohort_key != COHORT_KEY or cohort_key in bundle["admission"]["excluded_v1_cohort_keys"] or operation not in OPERATIONS:
        raise PermissionError("Protected cohort or operation is not admitted")
    # Once release starts, all real development admission is permanently locked.
    markers = ("holdout-release-started.json", "holdout-release-completed.json",
               "stage-11-release-started.json", "stage-11-completion.json", "stage-12-completion.json")
    if any((PROJECT_ROOT / "data/manifests/v2" / marker).exists() for marker in markers):
        raise PermissionError("Post-release real development and training admission is locked")
    path = Path(path).resolve()
    allowed = (PROJECT_ROOT / "data/manifests/v2/enrollments").resolve()
    if not path.is_relative_to(allowed) or path.is_symlink():
        raise PermissionError("Enrollment manifest must remain under the registered manifest directory")
    sidecar = project_path(path.with_suffix(".sha256").relative_to(PROJECT_ROOT).as_posix())
    if sha256_file(path) != sidecar.read_text(encoding="ascii").strip():
        raise ValueError("Immutable enrollment manifest changed")
    data = read_json(path)
    if data["status"] != "enrolled" or data["cohort_key"] != cohort_key or data["protocol_freeze_sha256"] != bundle["freeze_sha256"] or operation not in data["allowed_operations"]:
        raise PermissionError("Enrollment identity, protocol or operation does not match")
    if data.get("raw_v1_holdout_opened") is not False:
        raise PermissionError("Enrollment cannot assert protected holdout access")
    if set(data["allowed_operations"]) != OPERATIONS or (operation == "stage9_development" and "stage9_development" not in data):
        raise PermissionError("Operation scope is not supported by this enrollment")
    candidate = next(x for x in bundle["admission"]["candidate_sources"] if x["role"] == "historical_expansion_candidate_only")
    source = data["event_source"]
    if source["dataset"] != candidate["dataset"] or source["revision"] != candidate["revision"] or source["upstream_split"] not in candidate["candidate_splits"]:
        raise PermissionError("Unregistered upstream source")
    for binding in data["evidence_bindings"]:
        check_binding(binding)
    metadata = [{k: v for k, v in member.items() if k != "split"} for member in data["members"]]
    expected_members, expected_split = temporal_memberships(metadata, bundle["protocol"])
    if expected_members != data["members"] or expected_split != data["temporal_split"]:
        raise ValueError("Frozen temporal memberships changed")
    ids = {r["matchId"] for r in data["members"]}
    development = {r["matchId"] for r in data["members"] if r["split"] in {"train", "validation"}}
    if ids & set(data["excluded_v1_asia_ids"]) or not set(data["profile"]["ids"]) <= development:
        raise PermissionError("Protected or holdout identity in development plan")
    if "stage9_development" in data and not set(data["stage9_development"]["ids"]) <= development:
        raise PermissionError("Holdout identity in stage 9 development plan")
    if not all(x["passed"] for x in data["v1_separation"]):
        raise PermissionError("Unverified v1 separation")
    from .enrollment_checks import verify_registered_content
    data["_source_verification"] = verify_registered_content(data, bundle)
    return data


def authorize_profile_source(source_path: str | Path, descriptor_path: str | Path, cohort_key: str, bundle: dict):
    from .governance import FixtureSource
    import pyarrow.parquet as pq

    descriptor_path = project_path(str(Path(descriptor_path).resolve().relative_to(PROJECT_ROOT)))
    artifacts = (PROJECT_ROOT / "artifacts/training-v2").resolve()
    if not descriptor_path.is_relative_to(artifacts):
        raise PermissionError("Profile descriptor is outside v2 artifacts")
    sidecar = project_path(descriptor_path.with_suffix(".sha256").relative_to(PROJECT_ROOT).as_posix())
    if sha256_file(descriptor_path) != sidecar.read_text(encoding="ascii").strip():
        raise ValueError("Profile source descriptor changed")
    descriptor = read_json(descriptor_path)
    enrollment_path = check_binding(descriptor["enrollment"])
    scope = descriptor.get("scope", "profile")
    if scope not in {"profile", "stage9_development"}:
        raise PermissionError("Unknown development source scope")
    enrollment = verify_enrollment(enrollment_path, cohort_key, "run_pipeline" if scope == "profile" else scope, bundle)
    expected = project_path(descriptor["source"]["path"])
    if Path(source_path).absolute() != expected or not expected.is_relative_to(artifacts):
        raise PermissionError("Requested path is not the registered profile source")
    check_binding(descriptor["source"])
    if descriptor["status"] != "profile_source_completed" or descriptor["expected_rows"] != enrollment[scope]["expected_rows"]:
        raise ValueError("Profile identity coverage changed")
    actual = Counter()
    with pq.ParquetFile(expected) as parquet:
        for batch in parquet.iter_batches(columns=["matchId"], batch_size=5000, use_threads=False):
            actual.update(batch.column(0).to_pylist())
    if dict(actual) != descriptor["expected_rows"]:
        raise PermissionError("Unregistered, missing or duplicated source identities")
    return FixtureSource(expected, descriptor["source"]["sha256"], enrollment["event_source"]["revision"], cohort_key, True, False, tuple(sorted(actual)))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index")
    parser.add_argument("--output")
    parser.add_argument("--verify")
    parser.add_argument("--cohort-key", default=COHORT_KEY)
    parser.add_argument("--operation", default="run_pipeline")
    args = parser.parse_args()
    result = verify_enrollment(args.verify, args.cohort_key, args.operation) if args.verify else build_enrollment(args.index, args.output)
    print(json.dumps({"status": result["status"], "cohort_key": result["cohort_key"], "matches": len(result["members"]), "split": result["temporal_split"], "profile_matches": len(result["profile"]["ids"])}))
