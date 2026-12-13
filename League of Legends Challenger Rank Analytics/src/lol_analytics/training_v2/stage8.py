"""Development-only source adapter and measured stage-8 baseline profile."""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import sqlite3
import time
import uuid

from .enrollment import COHORT_KEY, check_binding, read_json, verify_enrollment
from .features import PROJECTED_COLUMNS
from .governance import PROJECT_ROOT, load_bundle, sha256_file
from .source_index import record
from .streaming import _control, atomic_json, output_path, run_pipeline


def materialize_profile(enrollment_path: str | Path, directory: str | Path, control_path: Path | None = None, *, scope: str = "profile") -> dict:
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    if scope not in {"profile", "stage9_development"}:
        raise PermissionError("Only registered development source scopes are supported")
    enrollment = verify_enrollment(enrollment_path, COHORT_KEY, "profile_development" if scope == "profile" else scope)
    selection = enrollment[scope]
    directory = output_path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    targets = set(selection["ids"])
    development = {r["matchId"] for r in enrollment["members"] if r["split"] in {"train", "validation"}}
    timestamps = {r["matchId"]: r["gameStartTimestamp"] for r in enrollment["members"]}
    target_array = pa.array(sorted(targets))
    temporary = directory / ("events." + uuid.uuid4().hex + ".tmp")
    writer = None
    schema = None
    counts = Counter()
    context_ids = set()
    groups_read = 0
    rows_decoded = 0
    started = time.perf_counter()
    try:
        for planned in selection["plan"]:
            shard = read_json(check_binding(planned["shard_index"]))
            cache = check_binding(shard["cache"])
            with pq.ParquetFile(cache, pre_buffer=False, memory_map=False) as parquet:
                columns = [c for c in PROJECTED_COLUMNS if c in parquet.schema_arrow.names]
                indexed = {g["row_group"]: g for g in shard["row_groups"]}
                if len(set(planned["row_groups"])) != len(planned["row_groups"]):
                    raise ValueError("Duplicate payload row group in profile plan")
                for group in planned["row_groups"]:
                    request = _control(control_path)
                    if request == "checkpoint_and_stop":
                        raise RuntimeError("Supervisor requested stop before profile extraction")
                    # Recheck identities against the actual, checksum-bound file before
                    # decoding any payload column. Mixed holdout/v1 groups are refused.
                    identities = Counter(parquet.read_row_group(group, columns=["matchId"], use_threads=False).column(0).to_pylist())
                    if dict(identities) != indexed[group]["identities"] or not set(identities) <= development:
                        raise PermissionError("Payload row group contains an unauthorized identity")
                    context_ids.update(identities)
                    batch_size = 2500 if request == "reduce_batch" else 5000
                    for batch in parquet.iter_batches(row_groups=[group], columns=columns, batch_size=batch_size, use_threads=False):
                        rows_decoded += batch.num_rows
                        table = pa.Table.from_batches([batch])
                        table = table.filter(pc.is_in(table["matchId"], value_set=target_array)).replace_schema_metadata(None)
                        if table.num_rows == 0:
                            continue
                        ids = table["matchId"].to_pylist()
                        starts = table["gameStartTimestamp"].to_pylist()
                        if any(timestamps[identity] != timestamp for identity, timestamp in zip(ids, starts)):
                            raise ValueError("Event timestamp differs from frozen metadata membership")
                        counts.update(ids)
                        if writer is None:
                            schema = table.schema
                            writer = pq.ParquetWriter(temporary, schema, compression="snappy")
                        if table.schema != schema:
                            table = table.cast(schema)
                        writer.write_table(table, row_group_size=5000)
                    groups_read += 1
            if sha256_file(cache) != shard["cache"]["sha256"]:
                raise ValueError("Source cache changed during payload reading")
        if dict(counts) != selection["expected_rows"]:
            raise ValueError("Profile is missing source rows or includes duplicate coverage")
    finally:
        if writer is not None:
            writer.close()
    final = directory / "events.parquet"
    temporary.replace(final)
    descriptor = {"schema_version": 1, "status": "profile_source_completed", "enrollment": record(Path(enrollment_path).resolve()), "source": record(final), "expected_rows": dict(counts), "coverage": "All occurrences of selected IDs from every shard of the pinned upstream train split", "duration_seconds": time.perf_counter() - started, "row_groups_decoded": groups_read, "rows_decoded_in_registered_development_groups": rows_decoded, "registered_development_context_ids": len(context_ids), "profile_matches": len(targets), "profile_event_rows": sum(counts.values()), "extra_development_ids_filtered_before_event_dict_parsing": len(context_ids - targets), "holdout_or_v1_payloads_decoded": False}
    descriptor["scope"] = scope
    path = directory / "profile-source.json"
    atomic_json(path, descriptor)
    path.with_suffix(".sha256").write_text(sha256_file(path) + "\n", encoding="ascii")
    return dict(descriptor, descriptor_path=str(path))


def fit_profile_baselines(frame, enrollment: dict, contract: dict, directory: Path, control_path: Path | None = None) -> dict:
    import joblib
    import numpy as np
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import accuracy_score, brier_score_loss, log_loss, roc_auc_score
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    membership = {r["matchId"]: r["split"] for r in enrollment["members"]}
    if frame["matchId"].duplicated().any() or set(frame["matchId"]) != set(enrollment["profile"]["ids"]):
        raise ValueError("Unexpected profile feature membership")
    frame = frame.copy()
    frame["split"] = frame["matchId"].map(membership)
    if not set(frame["split"]) <= {"train", "validation"}:
        raise PermissionError("Profile fitting cannot consume holdout")
    models = {}
    for key, model_contract in contract["models"].items():
        if _control(control_path) == "checkpoint_and_stop":
            raise RuntimeError("Supervisor requested stop before baseline fitting")
        horizon = model_contract["horizon_minutes"]
        names = model_contract["required_features"]
        if any(model_contract["features"][name]["available_at_ms"] > horizon * 60000 for name in names):
            raise ValueError("Feature exceeds the declared horizon")
        train = frame.loc[frame[f"eligible_{horizon}m"] & frame["split"].eq("train")]
        validation = frame.loc[frame[f"eligible_{horizon}m"] & frame["split"].eq("validation")]
        if len(train) < 200 or len(validation) < 50 or train["win"].nunique() != 2 or validation["win"].nunique() != 2:
            raise ValueError("Insufficient eligible profile rows or classes for " + key)
        x_train = train[names].astype(float)
        x_validation = validation[names].astype(float)
        if x_train.isna().all().any():
            raise ValueError("All-missing training feature: " + str(x_train.columns[x_train.isna().all()].tolist()))
        if np.isinf(x_train.to_numpy()).any() or np.isinf(x_validation.to_numpy()).any():
            raise ValueError("Infinite feature value")
        started = time.perf_counter()
        preprocessing = make_pipeline(SimpleImputer(strategy="median"), StandardScaler())
        train_array = preprocessing.fit_transform(x_train)
        validation_array = preprocessing.transform(x_validation)
        preprocessing_seconds = time.perf_counter() - started
        classifier = LogisticRegression(C=enrollment["profile"]["baseline_C"], solver="lbfgs", max_iter=2000, tol=1e-4, random_state=42)
        started = time.perf_counter()
        classifier.fit(train_array, train["win"].astype(int))
        fit_seconds = time.perf_counter() - started
        if classifier.n_iter_[0] >= classifier.max_iter:
            raise ValueError("Profile baseline did not converge")
        probability = classifier.predict_proba(validation_array)[:, 1]
        truth = validation["win"].astype(int)
        artifact = directory / f"profile-baseline-{horizon}m.joblib"
        joblib.dump({"preprocessing": preprocessing, "classifier": classifier, "features": names, "cohort_key": enrollment["cohort_key"], "purpose": "resource profile baseline, not final model selection"}, artifact)
        models[key] = {"training_matches": len(train), "validation_matches": len(validation), "features": names, "C": classifier.C, "fit_count": 1, "preprocessing_fit_on": "profile train only", "preprocessing_seconds": preprocessing_seconds, "fit_seconds": fit_seconds, "iterations": int(classifier.n_iter_[0]), "validation_metrics": {"roc_auc": float(roc_auc_score(truth, probability)), "log_loss": float(log_loss(truth, probability, labels=[0, 1])), "brier_score": float(brier_score_loss(truth, probability)), "accuracy": float(accuracy_score(truth, probability >= 0.5))}, "artifact": record(artifact), "holdout_used": False, "model_selection_performed": False}
    return models


def validate_profile_quality(quality: dict, expected_matches: int) -> None:
    counts = quality["counts"]
    required = ["rows_seen", "unique_events", "duplicate_events", "conflicting_events", "matches_written", "matches_seen", "matches_pending", "valid_matches", "invalid_matches", "eligible_10m", "excluded_10m", "eligible_20m", "excluded_20m"]
    if any(not isinstance(counts.get(name), int) or isinstance(counts[name], bool) or counts[name] < 0 for name in required):
        raise ValueError("Invalid profile accounting value")
    if counts["rows_seen"] != counts["unique_events"] + counts["duplicate_events"] + counts["conflicting_events"]:
        raise ValueError("Event accounting does not reconcile")
    if not counts["eligible_20m"] <= counts["eligible_10m"] <= counts["valid_matches"]:
        raise ValueError("Horizon eligibility exceeds valid match accounting")
    if quality["status"] != "completed" or not 200 <= expected_matches <= 500:
        raise ValueError("Profile is incomplete or outside the registered size range")
    if counts["matches_written"] != expected_matches or counts["matches_seen"] != expected_matches or counts["matches_pending"] != 0:
        raise ValueError("Profile identity accounting does not reconcile")
    if counts["valid_matches"] + counts["invalid_matches"] != expected_matches:
        raise ValueError("Valid and excluded match accounting does not reconcile")
    for horizon in (10, 20):
        if counts[f"eligible_{horizon}m"] + counts[f"excluded_{horizon}m"] != expected_matches:
            raise ValueError("Horizon accounting does not reconcile")
    # Invalid matches remain excluded by the frozen extractor. The baseline fit
    # separately requires >=200 train and >=50 validation eligible rows per horizon.
    if counts["valid_matches"] < 250:
        raise ValueError("Insufficient valid matches for the development profile")


def run_profile(enrollment_path: str | Path, directory: str | Path, control_path: str | Path) -> dict:
    import pandas as pd
    import pyarrow.parquet as pq
    from .auditing import PathAudit
    from .preflight import run_preflight
    from .integrity import code_fingerprints

    output, control = output_path(directory), output_path(control_path)
    output.mkdir(parents=True, exist_ok=True)
    bundle = load_bundle()
    guard = PathAudit()
    guard.install()
    code_at_start = code_fingerprints()
    started = time.perf_counter()
    enrollment = verify_enrollment(enrollment_path, COHORT_KEY, "profile_development", bundle)
    preflight = run_preflight(output / "preflight", enrollment_path=enrollment_path)
    if preflight["status"] != "ready_for_profiling":
        raise RuntimeError("Stage 8 preflight is not ready")
    source = materialize_profile(enrollment_path, output / "source", control)
    pipeline_started = time.perf_counter()
    quality = run_pipeline(PROJECT_ROOT / source["source"]["path"], output / "pipeline", cohort_key=COHORT_KEY, source_manifest=source["descriptor_path"], control_path=control, batch_size=5000, part_matches=128)
    pipeline_seconds = time.perf_counter() - pipeline_started
    validate_profile_quality(quality, len(enrollment["profile"]["ids"]))
    with sqlite3.connect(output / "pipeline/state.sqlite") as db:
        parts = [x[0] for x in db.execute("SELECT id FROM parts ORDER BY id")]
    frame = pd.concat([pq.read_table(output / "pipeline/features" / f"part-{part:06d}.parquet").to_pandas() for part in parts], ignore_index=True)
    models = fit_profile_baselines(frame, enrollment, bundle["contract"], output, control)
    baseline = read_json(PROJECT_ROOT / "data/manifests/v2/baseline-inventory.json")
    integrity = []
    for item in baseline["repository"]["tracked_files"] + baseline["v1"]["artifact_checks"]:
        expected = item.get("sha256") or item["expected_sha256"]
        integrity.append({"path": item["path"], "passed": sha256_file(PROJECT_ROOT / item["path"]) == expected})
    if not all(x["passed"] for x in integrity) or guard.violation_count:
        raise RuntimeError("V1 integrity or I/O audit failed")
    load_bundle()
    duration = time.perf_counter() - started
    disk_bytes = sum(p.stat().st_size for p in output.rglob("*") if p.is_file())
    report = {"schema_version": 1, "stage": 8, "status": "completed", "profiling_performed": True, "actual_real_matches_processed": len(frame), "actual_real_training_performed": True, "training_scope": "One C=1 resource baseline per horizon, fitted on profile train only", "stage9_ready_pending_supervisor_and_tests": True, "enrollment": record(Path(enrollment_path).resolve()), "source_descriptor": record(Path(source["descriptor_path"])), "profile_event_rows": source["profile_event_rows"], "duration_seconds": duration, "source_adapter_seconds": source["duration_seconds"], "pipeline_seconds": pipeline_seconds, "pipeline_phase_seconds": quality.get("phase_timings_seconds", {}), "events_per_second_pipeline": source["profile_event_rows"] / pipeline_seconds, "matches_per_second_pipeline": len(frame) / pipeline_seconds, "disk_bytes_worker": disk_bytes, "quality_counts": quality["counts"], "quality_reason_counts": quality["quality_reason_counts"], "models": models, "population_verification": enrollment["population_verification"], "holdout_v1_payload_decoded": False, "holdout_v2_payload_decoded": False, "frozen_policy_changed": False, "v1_integrity": integrity, "io_audit": guard.report(), "next_stage": "Scale the frozen development-only source plan; retain temporal memberships and leave holdout sealed", "recommended_batch_rows": 5000, "recommended_part_matches": 128}
    if code_fingerprints() != code_at_start:
        raise RuntimeError("Implementation or verification code changed during the profile")
    report["code_fingerprints"] = code_at_start
    report["independent_source_verification"] = enrollment["_source_verification"]
    atomic_json(output / "stage8-profile.json", report)
    print(json.dumps({"status": report["status"], "matches": len(frame), "event_rows": source["profile_event_rows"], "duration_seconds": duration}), flush=True)
    return report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--enrollment", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--control", required=True)
    args = parser.parse_args()
    run_profile(args.enrollment, args.output, args.control)
