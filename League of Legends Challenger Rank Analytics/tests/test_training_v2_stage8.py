"""Admission and payload isolation checks use generated sources only."""
from copy import deepcopy
import json
from pathlib import Path
import uuid

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from lol_analytics.training_v2 import stage8
from lol_analytics.training_v2.enrollment import temporal_memberships, verify_enrollment
from lol_analytics.training_v2.governance import PROJECT_ROOT, authorize_source, load_bundle
from lol_analytics.training_v2.preflight import run_preflight
from lol_analytics.training_v2.source_index import record
from lol_analytics.training_v2.streaming import atomic_json


@pytest.fixture
def directory():
    path = PROJECT_ROOT / "artifacts/training-v2" / ("stage8-tests-" + uuid.uuid4().hex)
    path.mkdir()
    return path


def test_temporal_enrollment_preserves_ties_and_rejects_outcomes():
    protocol = load_bundle()["protocol"]
    rows = [{"matchId": str(i), "gameStartTimestamp": 1742000000000 + i // 2} for i in range(100)]
    members, split = temporal_memberships(list(reversed(rows)), protocol)
    assert split["counts"] == {"train": 70, "validation": 14, "holdout": 16}
    assert max(x["gameStartTimestamp"] for x in members if x["split"] == "train") < min(x["gameStartTimestamp"] for x in members if x["split"] == "validation")
    rows[0]["win"] = 1
    with pytest.raises(ValueError, match="outcome-free"):
        temporal_memberships(rows, protocol)


def test_separate_enrollment_does_not_enable_unknown_sources_or_holdout(directory):
    bundle = load_bundle()
    with pytest.raises(PermissionError):
        authorize_source(directory / "never-opened.parquet", "unknown", bundle)
    with pytest.raises(PermissionError):
        verify_enrollment(directory / "never-opened.json", "future_europe_500", "run_pipeline")
    with pytest.raises(PermissionError):
        verify_enrollment(directory / "never-opened.json", "historical_asia_unseen_v2", "release_holdout")
    assert not list(directory.iterdir())


def synthetic_plan(directory):
    path = directory / "generated.parquet"
    table = pa.table({"matchId": ["train"] * 4 + ["validation"] * 4 + ["holdout"] * 4, "eventId": list(range(12)), "timestamp": list(range(12)), "gameStartTimestamp": [1742000000000] * 12, "type": ["GENERATED"] * 12, "winningTeam": [100] * 12})
    pq.write_table(table, path, row_group_size=4)
    index_path = directory / "identities.json"
    atomic_json(index_path, {"cache": record(path), "row_groups": [{"row_group": i, "identities": {identity: 4}} for i, identity in enumerate(["train", "validation", "holdout"])]})
    enrollment_path = directory / "synthetic-enrollment.json"
    atomic_json(enrollment_path, {"synthetic_test_only": True})
    enrollment = {"members": [{"matchId": identity, "gameStartTimestamp": 1742000000000, "split": identity} for identity in ["train", "validation", "holdout"]], "profile": {"ids": ["train", "validation"], "expected_rows": {"train": 4, "validation": 4}, "plan": [{"shard_index": record(index_path), "row_groups": [0, 1]}]}}
    return enrollment_path, enrollment


def test_adapter_only_decodes_registered_development_payloads(directory, monkeypatch):
    enrollment_path, enrollment = synthetic_plan(directory)
    monkeypatch.setattr(stage8, "verify_enrollment", lambda *args, **kwargs: enrollment)
    result = stage8.materialize_profile(enrollment_path, directory / "output")
    data = pq.read_table(PROJECT_ROOT / result["source"]["path"])
    assert set(data["matchId"].to_pylist()) == {"train", "validation"}
    assert result["profile_event_rows"] == 8
    assert result["row_groups_decoded"] == 2
    assert not result["holdout_or_v1_payloads_decoded"]


def test_adapter_refuses_holdout_group_before_decoding_payload(directory, monkeypatch):
    enrollment_path, enrollment = synthetic_plan(directory)
    enrollment["profile"]["plan"][0]["row_groups"] = [2]
    monkeypatch.setattr(stage8, "verify_enrollment", lambda *args, **kwargs: enrollment)
    original = pq.ParquetFile
    payload_calls = []

    class Observed:
        def __init__(self, *args, **kwargs):
            self.wrapped = original(*args, **kwargs)
            self.schema_arrow = self.wrapped.schema_arrow
        def __enter__(self):
            return self
        def __exit__(self, *args):
            self.wrapped.close()
        def read_row_group(self, *args, **kwargs):
            assert kwargs["columns"] == ["matchId"]
            return self.wrapped.read_row_group(*args, **kwargs)
        def iter_batches(self, *args, **kwargs):
            payload_calls.append(kwargs["row_groups"])
            return self.wrapped.iter_batches(*args, **kwargs)

    monkeypatch.setattr(pq, "ParquetFile", Observed)
    with pytest.raises(PermissionError, match="unauthorized identity"):
        stage8.materialize_profile(enrollment_path, directory / "output")
    assert payload_calls == []
    assert not (directory / "output/profile-source.json").exists()


def test_adapter_rejects_incomplete_event_coverage(directory, monkeypatch):
    enrollment_path, enrollment = synthetic_plan(directory)
    enrollment["profile"]["expected_rows"]["train"] = 5
    monkeypatch.setattr(stage8, "verify_enrollment", lambda *args, **kwargs: enrollment)
    with pytest.raises(ValueError, match="missing source rows"):
        stage8.materialize_profile(enrollment_path, directory / "output")
    assert not (directory / "output/profile-source.json").exists()


def test_profile_fit_rejects_holdout_before_any_estimator_fit(directory):
    import pandas as pd
    frame = pd.DataFrame({"matchId": ["holdout"]})
    enrollment = {"members": [{"matchId": "holdout", "split": "holdout"}], "profile": {"ids": ["holdout"]}}
    with pytest.raises(PermissionError, match="cannot consume holdout"):
        stage8.fit_profile_baselines(frame, enrollment, load_bundle()["contract"], directory)
    assert not list(directory.glob("*.joblib"))


def test_preflight_rejects_bad_enrollment_even_with_working_https(directory):
    from io import BytesIO
    def opener(url, timeout):
        return BytesIO(json.dumps({"sha": url.rsplit("/", 1)[1]}).encode())
    result = run_preflight(directory / "preflight", opener=opener, enrollment_path=directory / "unknown.json")
    assert result["status"] == "blocked"
    assert result["metadata_network_probe"]["status"] == "passed"
    assert result["enrolled_real_cohorts"] == 0
    assert not result["source_event_open_attempted"]


def test_changed_enrollment_is_rejected_before_evidence_loading(directory, monkeypatch):
    from lol_analytics.training_v2 import enrollment as module
    bundle = load_bundle()
    monkeypatch.setattr(module, "PROJECT_ROOT", directory)
    monkeypatch.setattr(module, "project_path", lambda relative: directory / relative)
    folder = directory / "data/manifests/v2/enrollments"
    folder.mkdir(parents=True)
    path = folder / "changed.json"
    path.write_text('{"status":"enrolled"}', encoding="utf-8")
    path.with_suffix(".sha256").write_text("0" * 64, encoding="ascii")
    with pytest.raises(ValueError, match="Immutable enrollment"):
        verify_enrollment(path, "historical_asia_unseen_v2", "run_pipeline", bundle)


def test_baseline_imputation_and_scaling_are_fitted_on_train_only(directory):
    import joblib
    import pandas as pd
    contract = load_bundle()["contract"]
    names = contract["models"]["mid_20m"]["required_features"]
    rows = []
    members = []
    for index in range(450):
        split = "train" if index < 350 else "validation"
        identity = "generated-" + str(index)
        rows.append({"matchId": identity, "eligible_10m": True, "eligible_20m": True, "win": index % 2, **{name: (1.0 if index % 2 == 0 else 3.0) if split == "train" else 9999.0 for name in names}})
        members.append({"matchId": identity, "split": split})
    enrollment = {"cohort_key": "synthetic-test-only", "members": members, "profile": {"ids": [r["matchId"] for r in rows], "baseline_C": 1.0}}
    result = stage8.fit_profile_baselines(pd.DataFrame(rows), enrollment, contract, directory)
    for model in result.values():
        saved = joblib.load(PROJECT_ROOT / model["artifact"]["path"])
        assert set(saved["preprocessing"][0].statistics_) == {2.0}
        assert set(saved["preprocessing"][1].mean_) == {2.0}
        assert model["training_matches"] == 350 and model["validation_matches"] == 100
        assert not model["holdout_used"] and not model["model_selection_performed"]


def test_profile_excludes_invalid_matches_and_requires_complete_accounting():
    quality = {"status": "completed", "counts": {"rows_seen": 5000, "unique_events": 5000, "duplicate_events": 0, "conflicting_events": 0, "matches_written": 450, "matches_seen": 450, "matches_pending": 0, "valid_matches": 430, "invalid_matches": 20, "eligible_10m": 420, "excluded_10m": 30, "eligible_20m": 310, "excluded_20m": 140}}
    stage8.validate_profile_quality(quality, 450)
    quality["counts"]["invalid_matches"] = 0
    with pytest.raises(ValueError, match="accounting"):
        stage8.validate_profile_quality(quality, 450)


@pytest.mark.parametrize("identity", ["", " ", None, 5, True])
def test_temporal_membership_rejects_invalid_identities(identity):
    rows = [{"matchId": identity, "gameStartTimestamp": 1742000000000}] + [{"matchId": str(i), "gameStartTimestamp": 1742000000000 + i} for i in range(1, 10)]
    with pytest.raises(ValueError, match="identity"):
        temporal_memberships(rows, load_bundle()["protocol"])


def test_membership_is_recomputed_from_authoritative_metadata():
    from lol_analytics.training_v2.enrollment_checks import verify_membership
    protocol = load_bundle()["protocol"]
    rows = [{"matchId": str(i), "gameStartTimestamp": 1742000000000 + i} for i in range(100)]
    members, split = temporal_memberships(rows, protocol)
    data = {"members": members, "temporal_split": split, "excluded_v1_asia_ids": []}
    source_counts = {r["matchId"]: 20 for r in rows}
    verify_membership(data, rows, source_counts, set(), protocol)
    forged_rows = deepcopy(rows)
    forged_rows[0]["gameStartTimestamp"] -= 1000
    data["members"], data["temporal_split"] = temporal_memberships(forged_rows, protocol)
    with pytest.raises(ValueError, match="authoritative"):
        verify_membership(data, rows, source_counts, set(), protocol)


def test_source_plan_requires_all_occurrences_and_excludes_shared_holdout_groups():
    from lol_analytics.training_v2.enrollment_checks import derive_plans
    members = [{"matchId": identity, "split": split} for identity, split in [("train-a", "train"), ("train-b", "train"), ("train-c", "train"), ("validation", "validation"), ("holdout", "holdout")]]
    indexes = [{"row_groups": [{"row_group": 0, "identities": {"train-a": 5}}, {"row_group": 1, "identities": {"train-a": 7, "holdout": 4}}, {"row_group": 2, "identities": {"train-b": 3, "train-c": 6}}, {"row_group": 3, "identities": {"validation": 2}}]}]
    profile, stage9 = derive_plans(members, indexes, [{"path": "generated", "sha256": "fixture"}], profile_train=2, profile_validation=1)
    assert profile["expected_rows"] == {"train-b": 3, "train-c": 6, "validation": 2}
    assert profile["plan"][0]["row_groups"] == [2, 3]
    assert stage9["boundary_excluded_ids"] == ["train-a"]
    assert not profile["holdout_labels_authorized"]


def test_download_rejects_outside_cache_before_network(monkeypatch):
    from lol_analytics.training_v2.source_index import download
    def never_open(*args, **kwargs):
        pytest.fail("Unauthorized cache path reached network")
    monkeypatch.setattr("urllib.request.urlopen", never_open)
    with pytest.raises(PermissionError, match="outside v2 artifacts"):
        download("https://huggingface.co/not-requested", PROJECT_ROOT / ("not-a-cache-" + uuid.uuid4().hex), 10, "0" * 64)


def test_real_checkpoint_preserves_registered_source_provenance(directory):
    from lol_analytics.training_v2.streaming import Spool
    spool = Spool(directory / "state.sqlite", {"synthetic_only": False, "cohort_key": "generated-mode-check"}, resume=False)
    try:
        checkpoint = spool.checkpoint(directory)
        assert checkpoint["synthetic_only"] is False
        assert checkpoint["identity"]["cohort_key"] == "generated-mode-check"
    finally:
        spool.close()
