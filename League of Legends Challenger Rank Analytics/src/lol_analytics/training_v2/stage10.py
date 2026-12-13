"""Stage 10: fixed-parameter refit on accepted development features only."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import time

from .auditing import PathAudit
from .enrollment import COHORT_KEY, check_binding, read_json, verify_enrollment
from .governance import PROJECT_ROOT, load_bundle, sha256_file
from .integrity import code_fingerprints
from .source_index import record
from .streaming import _control, atomic_json, canonical_json, output_path

EXTENSIONS = {
    "src/lol_analytics/training_v2/stage10.py",
    "tests/test_training_v2_stage10.py",
    "scripts/run_training_v2_stage10.ps1",
    "scripts/stage10_training_v2_worker.ps1",
    "scripts/finalize_training_v2_stage10.py",
}
RELEASE_MARKERS = ("holdout-release-started.json", "holdout-release-completed.json",
                   "stage-11-release-started.json", "stage-11-completion.json")


def require_unreleased(root: Path = PROJECT_ROOT) -> None:
    for name in RELEASE_MARKERS:
        if (root / "data/manifests/v2" / name).exists():
            raise PermissionError("Refit is blocked after holdout release has started")


def validate_code_transition(previous: dict, current: dict) -> None:
    if any(current.get(path) != digest for path, digest in previous.items()):
        raise ValueError("Previously accepted code changed")
    if set(current) - set(previous) - EXTENSIONS:
        raise ValueError("Unreviewed additions outside stage 10")


def validate_selection(completion: dict, selection: dict, bundle: dict) -> None:
    from .stage9 import choose_best
    if selection["state"] != "validation_selected_train_fitted" or selection["final_refit_performed"] or selection["holdout_used"]:
        raise PermissionError("Selection is not sealed before refit")
    if set(completion["selected_models"]) != set(bundle["contract"]["models"]) or set(selection["models"]) != set(completion["selected_models"]):
        raise ValueError("Selection horizon set changed")
    for key, model in completion["selected_models"].items():
        frozen = selection["models"][key]
        expected = choose_best(model["candidates"], bundle["protocol"]["selection"]["float_tie_tolerance"])
        if frozen["selected_C"] != model["selected_C"] or model["selected_C"] != expected["C"]:
            raise ValueError("Selected regularization changed after validation")
        if model["features"] != frozen["features"] or model["features"] != bundle["contract"]["models"][key]["required_features"]:
            raise ValueError("Selected feature contract changed")
        if frozen["selected_artifact"] != model["selected_artifact"]:
            raise ValueError("Selected train-model artifact changed")


def verify_predecessor(path: str | Path) -> tuple[dict, dict]:
    path = Path(path).resolve()
    if not path.is_relative_to(PROJECT_ROOT / "data/manifests/v2"):
        raise PermissionError("Predecessor must be a project completion")
    data = read_json(path)
    if data["status"] != "stage_9_complete" or not data["stage9_completed"] or not all(data["gate_checks"].values()):
        raise PermissionError("Stage 9 is not complete")
    if data["final_refit_performed"] or data["holdout_v1_payload_decoded"] or data["holdout_v2_payload_decoded"]:
        raise PermissionError("Stage-9 lifecycle is incompatible with initial refit")
    for binding in data["evidence_bindings"] + [data["report"], data["predecessor_acceptance"]]:
        check_binding(binding)
    validate_code_transition(data["tested_code_fingerprints"], code_fingerprints())
    worker_binding = next(b for b in data["evidence_bindings"] if b["path"].endswith("/worker/stage9-development.json"))
    worker = read_json(check_binding(worker_binding))
    selection = read_json(check_binding(worker["selection"]))
    bundle = load_bundle()
    if selection["enrollment"] != data["enrollment"] or selection["protocol_freeze_sha256"] != bundle["freeze_sha256"]:
        raise ValueError("Selection enrollment or protocol changed")
    validate_selection(data, selection, bundle)
    require_unreleased()
    return data, worker


def load_development_features(completion: dict, enrollment: dict):
    import pandas as pd
    import pyarrow.parquet as pq
    bindings = [b for b in completion["evidence_bindings"] if "/pipeline/features/part-" in b["path"] and b["path"].endswith(".parquet")]
    if not bindings or len({b["path"] for b in bindings}) != len(bindings):
        raise ValueError("Missing or duplicate sealed feature parts")
    frames = [pq.read_table(check_binding(binding)).to_pandas() for binding in sorted(bindings, key=lambda b: b["path"])]
    frame = pd.concat(frames, ignore_index=True)
    expected = set(enrollment["stage9_development"]["ids"])
    if frame["matchId"].duplicated().any() or set(frame["matchId"]) != expected:
        raise PermissionError("Refit features differ from registered development IDs")
    if len(frame) != completion["actual_real_matches_processed"]:
        raise ValueError("Sealed development count changed")
    return frame


def fit_refit_models(frame, enrollment: dict, predecessor: dict, bundle: dict, output: Path, control: Path | None = None) -> dict:
    import joblib
    import numpy as np
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    require_unreleased()
    if frame["matchId"].duplicated().any() or set(frame["matchId"]) != set(enrollment["stage9_development"]["ids"]):
        raise PermissionError("Unregistered refit membership")
    members = {row["matchId"]: row for row in enrollment["members"]}
    if any(members[identity]["split"] not in {"train", "validation"} for identity in frame["matchId"]):
        raise PermissionError("Holdout cannot enter refit")
    boundary = enrollment["temporal_split"]["holdout_boundary_ms"]
    if any(members[identity]["gameStartTimestamp"] >= boundary for identity in frame["matchId"]):
        raise PermissionError("Refit membership reaches the holdout boundary")
    if any(members[row.matchId]["gameStartTimestamp"] != row.game_start_timestamp_ms for row in frame.itertuples()):
        raise ValueError("Feature timestamp differs from frozen metadata")
    settings = bundle["protocol"]["models"]
    results = {}
    for key, contract in bundle["contract"]["models"].items():
        if _control(control) == "checkpoint_and_stop":
            raise RuntimeError("Supervisor requested stop before refit")
        horizon, features = contract["horizon_minutes"], contract["required_features"]
        selected = predecessor["selected_models"][key]
        if selected["features"] != features or selected["selected_C"] not in settings["candidate_C"]:
            raise ValueError("Fixed model selection is incompatible with the contract")
        if any(contract["features"][name]["available_at_ms"] > horizon * 60000 for name in features):
            raise ValueError("Future feature in refit input")
        rows = frame.loc[frame[f"eligible_{horizon}m"]].copy()
        expected_count = selected["training_matches"] + selected["validation_matches"]
        if len(rows) != expected_count or not rows["valid_match"].all():
            raise ValueError("Eligible refit count differs from accepted development")
        if not rows["win"].isin([0, 1]).all() or set(rows["win"].astype(int)) != {0, 1}:
            raise ValueError("Refit needs valid binary labels and both classes")
        x = rows[features].astype(float)
        if x.isna().all().any() or np.isinf(x.to_numpy()).any():
            raise ValueError("All-missing or infinite refit feature")
        preprocessing = make_pipeline(SimpleImputer(strategy="median"), StandardScaler())
        started = time.perf_counter()
        transformed = preprocessing.fit_transform(x)
        preprocessing_seconds = time.perf_counter() - started
        classifier = LogisticRegression(C=selected["selected_C"], solver=settings["solver"],
            max_iter=settings["max_iter"], tol=settings["tol"], class_weight=settings["class_weight"],
            random_state=settings["random_state"])
        started = time.perf_counter()
        classifier.fit(transformed, rows["win"].astype(int))
        fit_seconds = time.perf_counter() - started
        if int(classifier.n_iter_[0]) >= settings["max_iter"]:
            raise ValueError("Fixed-parameter refit did not converge")
        ids = sorted(rows["matchId"])
        membership_digest = hashlib.sha256(canonical_json(ids).encode()).hexdigest()
        artifact = output / f"refit-inference-{horizon}m.joblib"
        fitted = dict(schema_version=1, model_key=key, horizon_minutes=horizon, features=features,
            preprocessing=preprocessing, classifier=classifier, selected_C=selected["selected_C"],
            cohort_key=enrollment["cohort_key"], fit_membership_sha256=membership_digest,
            fit_on="eligible train+validation", holdout_boundary_ms=boundary,
            calibration=None, decision_threshold=0.5, final_refit_performed=True)
        joblib.dump(fitted, artifact)
        loaded = joblib.load(artifact)
        sample = x.iloc[:min(16, len(x))]
        original = classifier.predict_proba(preprocessing.transform(sample))
        served = loaded["classifier"].predict_proba(loaded["preprocessing"].transform(sample))
        if not np.allclose(original, served, rtol=0, atol=1e-12) or not np.isfinite(served).all():
            raise ValueError("Serialized inference probabilities changed")
        if ((served < 0) | (served > 1)).any() or list(classifier.classes_) != [0, 1]:
            raise ValueError("Inference probability/class contract failed")
        results[key] = dict(horizon_minutes=horizon, features=features, selected_C=selected["selected_C"],
            refit_matches=len(rows), prior_train_matches=selected["training_matches"],
            prior_validation_matches=selected["validation_matches"], fit_count=1,
            preprocessing_fit_on="eligible train+validation only", preprocessing_seconds=preprocessing_seconds,
            fit_seconds=fit_seconds, iterations=int(classifier.n_iter_[0]), converged=True,
            fit_membership_sha256=membership_digest, fit_max_start_ms=int(rows["game_start_timestamp_ms"].max()),
            artifact=record(artifact), serialization_equivalent=True, dry_run_rows=len(sample),
            class_counts={str(int(k)): int(v) for k, v in rows["win"].value_counts().items()},
            imputer_statistics=preprocessing[0].statistics_.tolist(), scaler_mean=preprocessing[1].mean_.tolist(),
            decision_threshold=0.5, calibration=None, new_evaluation_metrics_computed=False, holdout_used=False)
    require_unreleased()
    return results


def run_stage10(predecessor_path: str | Path, directory: str | Path, control_path: str | Path) -> dict:
    output, control = output_path(directory), output_path(control_path)
    output.mkdir(parents=True, exist_ok=True)
    guard = PathAudit()
    guard.install()
    code_at_start = code_fingerprints()
    started = time.perf_counter()
    completion, worker = verify_predecessor(predecessor_path)
    bundle = load_bundle()
    enrollment_path = check_binding(completion["enrollment"])
    enrollment = verify_enrollment(enrollment_path, COHORT_KEY, "stage9_development", bundle)
    atomic_json(output / "progress.json", {"phase": "sealed_feature_verification"})
    frame = load_development_features(completion, enrollment)
    atomic_json(output / "progress.json", {"phase": "fixed_parameter_refit"})
    models = fit_refit_models(frame, enrollment, completion, bundle, output, control)
    inference = dict(schema_version=1, stage=10, status="refitted_inference_bundles_ready",
        predecessor=record(Path(predecessor_path).resolve()), enrollment=record(enrollment_path),
        selection=worker["selection"], protocol_freeze_sha256=bundle["freeze_sha256"],
        models=models, release_started_markers=["data/manifests/v2/"+name for name in RELEASE_MARKERS],
        holdout_release_authorized=False, new_evaluation_metrics_computed=False,
        population_verification=completion["population_verification"])
    atomic_json(output / "stage10-inference.json", inference)
    baseline = read_json(PROJECT_ROOT / "data/manifests/v2/baseline-inventory.json")
    integrity = [{"path": item["path"], "passed": sha256_file(PROJECT_ROOT/item["path"]) == (item.get("sha256") or item["expected_sha256"])}
        for item in baseline["repository"]["tracked_files"] + baseline["v1"]["artifact_checks"]]
    if not all(row["passed"] for row in integrity) or guard.violation_count:
        raise RuntimeError("V1 integrity or refit I/O audit failed")
    load_bundle()
    require_unreleased()
    if code_at_start != code_fingerprints():
        raise RuntimeError("Code changed during refit")
    result = dict(schema_version=1, stage=10, status="completed", final_refit_performed=True,
        model_fit_count=len(models), predecessor=record(Path(predecessor_path).resolve()),
        enrollment=record(enrollment_path), event_source=completion["event_source"],
        development_feature_matches=len(frame), models=models, inference_manifest=record(output/"stage10-inference.json"),
        reused_feature_parts=True, raw_event_extraction_repeated=False,
        duration_seconds=time.perf_counter()-started,
        disk_bytes_worker=sum(path.stat().st_size for path in output.rglob("*") if path.is_file()),
        code_fingerprints=code_at_start, independent_source_verification=enrollment["_source_verification"],
        v1_integrity=integrity, io_audit=guard.report(), holdout_v1_payload_decoded=False,
        holdout_v2_payload_decoded=False, new_evaluation_metrics_computed=False,
        frozen_policy_changed=False, population_verification=completion["population_verification"])
    atomic_json(output/"stage10-refit.json", result)
    atomic_json(output/"progress.json", {"phase": "completed"})
    print(json.dumps({"status": "completed", "refit_matches": {k:v["refit_matches"] for k,v in models.items()},
        "duration_seconds": result["duration_seconds"]}), flush=True)
    return result


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--predecessor", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--control", required=True)
    args = parser.parse_args()
    run_stage10(args.predecessor, args.output, args.control)

