"""Stage 9: full registered development extraction and preregistered model selection."""
from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import time

from .auditing import PathAudit
from .enrollment import COHORT_KEY, check_binding, read_json, verify_enrollment
from .governance import PROJECT_ROOT, load_bundle, sha256_file
from .integrity import code_fingerprints
from .source_index import record
from .stage8 import materialize_profile
from .streaming import _control, atomic_json, output_path, run_pipeline

EXTENSIONS = {
    "src/lol_analytics/training_v2/stage9.py",
    "tests/test_training_v2_stage9.py",
    "scripts/run_training_v2_stage9.ps1",
    "scripts/stage9_training_v2_worker.ps1",
    "scripts/finalize_training_v2_stage9.py",
}


def validate_code_transition(previous: dict, current: dict) -> None:
    if any(current.get(path) != digest for path, digest in previous.items()):
        raise ValueError("Previously accepted implementation changed")
    if set(current) - set(previous) - EXTENSIONS:
        raise ValueError("Unreviewed additions outside the stage-9 extension")


def verify_predecessor(path: str | Path) -> dict:
    path = Path(path).resolve()
    if not path.is_relative_to(PROJECT_ROOT / "data/manifests/v2"):
        raise PermissionError("Predecessor must be a project acceptance manifest")
    acceptance = read_json(path)
    if acceptance["status"] != "stages_1_through_8_verified_stage_9_ready" or not acceptance["stage9_ready"]:
        raise PermissionError("Stage 8 has not authorized the stage-9 transition")
    for name in ("audit_details", "report", "stage8_completion"):
        check_binding(acceptance[name])
    details = read_json(check_binding(acceptance["audit_details"]))
    completion = read_json(check_binding(acceptance["stage8_completion"]))
    if not all(completion["gate_checks"].values()):
        raise PermissionError("A predecessor completion gate failed")
    for binding in completion["evidence_bindings"] + completion["script_bindings"] + [completion["report_binding"]]:
        check_binding(binding)
    if details["current_code_fingerprints"] != completion["tested_code_fingerprints"]:
        raise ValueError("Predecessor code evidence disagrees")
    validate_code_transition(completion["tested_code_fingerprints"], code_fingerprints())
    load_bundle()
    return completion


def validate_quality(quality: dict, expected_matches: int, expected_rows: int) -> None:
    counts = quality["counts"]
    keys = ("rows_seen", "unique_events", "duplicate_events", "conflicting_events",
            "matches_seen", "matches_written", "matches_pending", "valid_matches",
            "invalid_matches", "eligible_10m", "excluded_10m", "eligible_20m", "excluded_20m")
    if any(not isinstance(counts.get(k), int) or isinstance(counts[k], bool) or counts[k] < 0 for k in keys):
        raise ValueError("Invalid development accounting")
    if quality["status"] != "completed" or quality["phase"] != "complete" or quality["synthetic_only"]:
        raise ValueError("Real development preparation is incomplete")
    if counts["rows_seen"] != expected_rows or counts["rows_seen"] != sum(counts[k] for k in ("unique_events", "duplicate_events", "conflicting_events")):
        raise ValueError("Event coverage does not reconcile")
    if counts["matches_seen"] != expected_matches or counts["matches_written"] != expected_matches or counts["matches_pending"]:
        raise ValueError("Development identities do not reconcile")
    if counts["valid_matches"] + counts["invalid_matches"] != expected_matches:
        raise ValueError("Valid/excluded accounting does not reconcile")
    if not counts["eligible_20m"] <= counts["eligible_10m"] <= counts["valid_matches"]:
        raise ValueError("Invalid horizon eligibility")
    for horizon in (10, 20):
        if counts[f"eligible_{horizon}m"] + counts[f"excluded_{horizon}m"] != expected_matches:
            raise ValueError("Horizon accounting does not reconcile")


def choose_best(candidates: list[dict], tolerance: float) -> dict:
    if not candidates:
        raise ValueError("Empty model grid")

    import math
    if any(not math.isfinite(row["metrics"][key]) for row in candidates for key in ("log_loss", "brier_score", "roc_auc")):
        raise ValueError("Non-finite candidate metric")
    remaining = list(candidates)
    for metric, minimize in (("log_loss", True), ("brier_score", True), ("roc_auc", False)):
        optimum = (min if minimize else max)(row["metrics"][metric] for row in remaining)
        remaining = [row for row in remaining if abs(row["metrics"][metric] - optimum) <= tolerance]
    return min(remaining, key=lambda row: row["C"])


def probability_metrics(truth, probability) -> dict:
    import numpy as np
    from sklearn.metrics import accuracy_score, brier_score_loss, log_loss, roc_auc_score
    y = np.asarray(truth, dtype=int)
    p = np.asarray(probability, dtype=float)
    if len(y) != len(p) or not np.isfinite(p).all() or ((p < 0) | (p > 1)).any():
        raise ValueError("Invalid validation probabilities")
    bins = np.minimum((p * 10).astype(int), 9)
    ece = 0.0
    for number in range(10):
        mask = bins == number
        if mask.any():
            ece += mask.mean() * abs(p[mask].mean() - y[mask].mean())
    return dict(roc_auc=float(roc_auc_score(y, p)), log_loss=float(log_loss(y, p, labels=[0, 1])),
                brier_score=float(brier_score_loss(y, p)),
                accuracy_at_0_5=float(accuracy_score(y, p >= 0.5)),
                expected_calibration_error_10_bins=float(ece))


def read_feature_frame(directory: Path, enrollment: dict):
    import pandas as pd
    import pyarrow.parquet as pq
    pipeline = output_path(directory)
    with sqlite3.connect("file:" + (pipeline / "state.sqlite").as_posix() + "?mode=ro", uri=True) as db:
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("Development checkpoint integrity failed")
        parts = list(db.execute("SELECT id,sha256,rows FROM parts ORDER BY id"))
    frames = []
    for number, digest, rows in parts:
        path = pipeline / "features" / f"part-{number:06d}.parquet"
        if sha256_file(path) != digest:
            raise ValueError("Committed development feature part changed")
        table = pq.read_table(path)
        if table.num_rows != rows:
            raise ValueError("Committed feature row count changed")
        frames.append(table.to_pandas())
    frame = pd.concat(frames, ignore_index=True)
    expected = set(enrollment["stage9_development"]["ids"])
    if frame["matchId"].duplicated().any() or set(frame["matchId"]) != expected:
        raise PermissionError("Feature membership differs from frozen development IDs")
    return frame


def fit_development_models(frame, enrollment: dict, bundle: dict, output: Path, control: Path | None = None) -> dict:
    import joblib
    import numpy as np
    import pandas as pd
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    expected = set(enrollment["stage9_development"]["ids"])
    if frame["matchId"].duplicated().any() or set(frame["matchId"]) != expected:
        raise PermissionError("Unregistered development feature membership")
    membership = {row["matchId"]: row["split"] for row in enrollment["members"]}
    frame = frame.copy()
    frame["split"] = frame["matchId"].map(membership)
    if not set(frame["split"]) <= {"train", "validation"}:
        raise PermissionError("Holdout cannot enter development fitting")
    protocol = bundle["protocol"]
    settings = protocol["models"]
    if settings["primary_family"] != "LogisticRegression" or settings["solver"] != "lbfgs" or settings["penalty"] != "l2":
        raise ValueError("Unsupported preregistered primary family")
    models = {}
    for key, contract in bundle["contract"]["models"].items():
        horizon = contract["horizon_minutes"]
        features = contract["required_features"]
        if any(contract["features"][name]["available_at_ms"] > horizon * 60000 for name in features):
            raise ValueError("Future feature in model contract")
        train = frame.loc[frame[f"eligible_{horizon}m"] & frame["split"].eq("train")]
        validation = frame.loc[frame[f"eligible_{horizon}m"] & frame["split"].eq("validation")]
        minimum = protocol["split"]["minimum_eligible_per_horizon"]
        if len(train) < minimum["train"] or len(validation) < minimum["validation"]:
            raise ValueError("Insufficient eligible development partition")
        if set(train["win"].astype(int)) != {0, 1} or set(validation["win"].astype(int)) != {0, 1}:
            raise ValueError("Both classes are required in scored development partitions")
        x_train, x_validation = train[features].astype(float), validation[features].astype(float)
        if x_train.isna().all().any():
            raise ValueError("All-missing training feature")
        if np.isinf(x_train.to_numpy()).any() or np.isinf(x_validation.to_numpy()).any():
            raise ValueError("Infinite model input")
        started = time.perf_counter()
        preprocessing = make_pipeline(SimpleImputer(strategy="median"), StandardScaler())
        train_array = preprocessing.fit_transform(x_train)
        validation_array = preprocessing.transform(x_validation)
        preprocessing_seconds = time.perf_counter() - started
        candidates, fitted, predictions = [], {}, []
        for strength in settings["candidate_C"]:
            if _control(control) == "checkpoint_and_stop":
                raise RuntimeError("Resource supervisor requested stop before fitting")
            classifier = LogisticRegression(C=strength, solver=settings["solver"], max_iter=settings["max_iter"],
                tol=settings["tol"], class_weight=settings["class_weight"], random_state=settings["random_state"])
            started = time.perf_counter()
            classifier.fit(train_array, train["win"].astype(int))
            elapsed = time.perf_counter() - started
            if int(classifier.n_iter_[0]) >= settings["max_iter"]:
                raise ValueError("A preregistered candidate did not converge")
            probability = classifier.predict_proba(validation_array)[:, 1]
            candidates.append(dict(C=float(strength), metrics=probability_metrics(validation["win"], probability),
                iterations=int(classifier.n_iter_[0]), fit_seconds=elapsed, converged=True))
            fitted[float(strength)] = classifier
            predictions.append(pd.DataFrame({"matchId": validation["matchId"].to_numpy(),
                "win": validation["win"].astype(int).to_numpy(), "probability": probability, "C": float(strength)}))
        best = choose_best(candidates, protocol["selection"]["float_tie_tolerance"])
        artifact = output / f"selected-train-model-{horizon}m.joblib"
        joblib.dump(dict(preprocessing=preprocessing, classifier=fitted[best["C"]], features=features,
            purpose="stage9 train-fitted validation-selected development model", final_refit_performed=False,
            cohort_key=enrollment["cohort_key"]), artifact)
        reloaded = joblib.load(artifact)
        served = reloaded["classifier"].predict_proba(reloaded["preprocessing"].transform(x_validation))[:, 1]
        reference = fitted[best["C"]].predict_proba(validation_array)[:, 1]
        if not np.allclose(served, reference, rtol=0, atol=1e-12):
            raise ValueError("Selected model serialization changed probabilities")
        prediction_path = output / f"validation-predictions-{horizon}m.csv"
        pd.concat(predictions, ignore_index=True).to_csv(prediction_path, index=False)
        models[key] = dict(horizon_minutes=horizon, features=features, training_matches=len(train),
            validation_matches=len(validation), training_class_counts={str(k): int(v) for k, v in train["win"].value_counts().items()},
            validation_class_counts={str(k): int(v) for k, v in validation["win"].value_counts().items()},
            preprocessing_fit_on="eligible train only", preprocessing_seconds=preprocessing_seconds,
            candidates=candidates, selected_C=best["C"], selected_validation_metrics=best["metrics"],
            selected_artifact=record(artifact), validation_predictions=record(prediction_path),
            serialization_equivalent=True, holdout_used=False, final_refit_performed=False,
            imputer_statistics=preprocessing[0].statistics_.tolist(), scaler_mean=preprocessing[1].mean_.tolist())
        print(json.dumps({"phase": "model_selection", "model": key, "train": len(train),
            "validation": len(validation), "selected_C": best["C"]}), flush=True)
    return models


def run_stage9(enrollment_path: str | Path, predecessor_path: str | Path, directory: str | Path, control_path: str | Path) -> dict:
    output, control = output_path(directory), output_path(control_path)
    output.mkdir(parents=True, exist_ok=True)
    guard = PathAudit()
    guard.install()
    code_at_start = code_fingerprints()
    started = time.perf_counter()
    predecessor = verify_predecessor(predecessor_path)
    bundle = load_bundle()
    enrollment_path = Path(enrollment_path).resolve()
    if record(enrollment_path) != predecessor["enrollment"]:
        raise PermissionError("Stage 9 must retain the accepted source enrollment")
    enrollment = verify_enrollment(enrollment_path, COHORT_KEY, "stage9_development", bundle)
    selection = enrollment["stage9_development"]
    atomic_json(output / "progress.json", {"phase": "source_adapter"})
    source = materialize_profile(enrollment_path, output / "source", control, scope="stage9_development")
    atomic_json(output / "progress.json", {"phase": "feature_pipeline", "expected_matches": len(selection["ids"])})
    pipeline_started = time.perf_counter()
    quality = run_pipeline(PROJECT_ROOT / source["source"]["path"], output / "pipeline",
        cohort_key=COHORT_KEY, source_manifest=source["descriptor_path"], control_path=control,
        batch_size=5000, part_matches=128)
    pipeline_seconds = time.perf_counter() - pipeline_started
    validate_quality(quality, len(selection["ids"]), sum(selection["expected_rows"].values()))
    frame = read_feature_frame(output / "pipeline", enrollment)
    atomic_json(output / "progress.json", {"phase": "model_selection", "quality_counts": quality["counts"]})
    models = fit_development_models(frame, enrollment, bundle, output, control)
    frozen_selection = dict(schema_version=1, stage=9, state="validation_selected_train_fitted",
        enrollment=record(enrollment_path), protocol_freeze_sha256=bundle["freeze_sha256"],
        models={key: {"selected_C": value["selected_C"], "features": value["features"],
            "selected_artifact": value["selected_artifact"]} for key, value in models.items()},
        final_refit_performed=False, holdout_used=False)
    atomic_json(output / "stage9-selection.json", frozen_selection)
    baseline = read_json(PROJECT_ROOT / "data/manifests/v2/baseline-inventory.json")
    integrity = [{"path": item["path"], "passed": sha256_file(PROJECT_ROOT / item["path"]) == (item.get("sha256") or item["expected_sha256"])}
        for item in baseline["repository"]["tracked_files"] + baseline["v1"]["artifact_checks"]]
    if not all(item["passed"] for item in integrity) or guard.violation_count:
        raise RuntimeError("V1 integrity or stage-9 I/O audit failed")
    load_bundle()
    if code_at_start != code_fingerprints():
        raise RuntimeError("Code changed during development execution")
    report = dict(schema_version=1, stage=9, status="completed",
        event_source=enrollment["event_source"], enrollment=record(enrollment_path),
        predecessor_acceptance=record(Path(predecessor_path).resolve()), source_descriptor=record(Path(source["descriptor_path"])),
        actual_real_matches_processed=len(frame), actual_event_rows=source["profile_event_rows"],
        actual_real_training_performed=True, model_fit_count=sum(len(m["candidates"]) for m in models.values()),
        quality_counts=quality["counts"], quality_reason_counts=quality["quality_reason_counts"],
        models=models, selection=record(output / "stage9-selection.json"),
        source_adapter_seconds=source["duration_seconds"], pipeline_seconds=pipeline_seconds,
        pipeline_phase_seconds=quality["phase_timings_seconds"], duration_seconds=time.perf_counter()-started,
        events_per_second_pipeline=source["profile_event_rows"]/pipeline_seconds,
        disk_bytes_worker=sum(p.stat().st_size for p in output.rglob("*") if p.is_file()),
        independent_source_verification=enrollment["_source_verification"], code_fingerprints=code_at_start,
        v1_integrity=integrity, io_audit=guard.report(), population_verification=enrollment["population_verification"],
        holdout_v1_payload_decoded=False, holdout_v2_payload_decoded=False, frozen_policy_changed=False,
        final_refit_performed=False, next_stage="Fixed-parameter refit and later governed evaluation; holdout remains sealed",
        recommended_batch_rows=5000, recommended_part_matches=128)
    atomic_json(output / "stage9-development.json", report)
    atomic_json(output / "progress.json", {"phase": "completed", "matches": len(frame)})
    print(json.dumps({"status": "completed", "matches": len(frame), "event_rows": report["actual_event_rows"],
        "fits": report["model_fit_count"], "duration_seconds": report["duration_seconds"]}), flush=True)
    return report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--enrollment", required=True)
    parser.add_argument("--predecessor", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--control", required=True)
    args = parser.parse_args()
    run_stage9(args.enrollment, args.predecessor, args.output, args.control)

