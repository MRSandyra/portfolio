"""Synthetic stage-10 lifecycle, refit and provenance checks."""
from copy import deepcopy
import uuid
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from lol_analytics.training_v2 import stage10
from lol_analytics.training_v2.governance import PROJECT_ROOT, load_bundle
from lol_analytics.training_v2.source_index import record

@pytest.fixture
def directory(monkeypatch):
    path=PROJECT_ROOT/"artifacts/training-v2"/("stage10-tests-"+uuid.uuid4().hex)
    path.mkdir()
    original = stage10.require_unreleased
    monkeypatch.setattr(stage10, "require_unreleased", lambda root=path: original(root))
    return path

def selected_models(bundle):
    result={}
    for key,contract in bundle["contract"]["models"].items():
        result[key]={"selected_C":0.1,"features":contract["required_features"],
            "training_matches":300,"validation_matches":80,
            "selected_artifact":{"path":"generated-model","sha256":"fixture"},
            "candidates":[{"C":C,"metrics":{"log_loss":loss,"brier_score":0.2,"roc_auc":0.8}}
                for C,loss in [(0.01,0.6),(0.1,0.4),(1.0,0.5)]]}
    return result

def synthetic_input():
    bundle=load_bundle()
    rows,members=[],[]
    names=bundle["contract"]["models"]["mid_20m"]["required_features"]
    for i in range(380):
        identity="generated-"+str(i)
        timestamp=1742000000000+i
        split="train" if i<300 else "validation"
        value=(1.0 if i%2==0 else 3.0) if i<300 else 9999.0
        rows.append({"matchId":identity,"game_start_timestamp_ms":timestamp,
            "eligible_10m":True,"eligible_20m":True,"valid_match":True,"win":i%2,
            **{name:value for name in names}})
        members.append({"matchId":identity,"gameStartTimestamp":timestamp,"split":split})
    enrollment={"cohort_key":"generated-test-only","members":members,
        "stage9_development":{"ids":[r["matchId"] for r in rows]},
        "temporal_split":{"holdout_boundary_ms":1742000001000}}
    predecessor={"selected_models":selected_models(bundle)}
    return pd.DataFrame(rows),enrollment,predecessor,bundle

def test_refit_transition_preserves_prior_code():
    prior={"old.py":"accepted"}
    current=dict(prior,**{"src/lol_analytics/training_v2/stage10.py":"new"})
    stage10.validate_code_transition(prior,current)
    with pytest.raises(ValueError,match="accepted code"):
        stage10.validate_code_transition(prior,{"old.py":"changed"})
    with pytest.raises(ValueError,match="Unreviewed"):
        stage10.validate_code_transition(prior,dict(prior,**{"unknown.py":"new"}))

@pytest.mark.parametrize("marker",stage10.RELEASE_MARKERS)
def test_refit_is_blocked_after_any_release_marker(directory,marker):
    stage10.require_unreleased(directory)
    path=directory/"data/manifests/v2"/marker
    path.parent.mkdir(parents=True)
    path.write_text("{}",encoding="utf-8")
    with pytest.raises(PermissionError,match="release has started"):
        stage10.require_unreleased(directory)

def selection_input():
    bundle=load_bundle()
    completion={"selected_models":selected_models(bundle)}
    selection={"state":"validation_selected_train_fitted","final_refit_performed":False,
        "holdout_used":False,"models":{key:{name:model[name] for name in
        ("selected_C","features","selected_artifact")} for key,model in completion["selected_models"].items()}}
    return completion,selection,bundle

def test_sealed_selection_is_accepted_without_new_grid_search():
    completion,selection,bundle=selection_input()
    stage10.validate_selection(completion,selection,bundle)

@pytest.mark.parametrize("field",["selected_C","features"])
def test_selection_cannot_change_after_validation(field):
    completion,selection,bundle=selection_input()
    key=next(iter(selection["models"]))
    selection["models"][key][field]=0.01 if field=="selected_C" else ["win"]
    with pytest.raises(ValueError):
        stage10.validate_selection(completion,selection,bundle)

def test_refit_learns_preprocessing_on_combined_development(directory):
    frame,enrollment,predecessor,bundle=synthetic_input()
    result=stage10.fit_refit_models(frame,enrollment,predecessor,bundle,directory)
    for model in result.values():
        assert model["refit_matches"]==380 and model["fit_count"]==1
        assert model["selected_C"]==0.1 and model["serialization_equivalent"]
        assert set(model["imputer_statistics"])=={3.0}
        assert all(value>1000 for value in model["scaler_mean"])
        assert model["preprocessing_fit_on"]=="eligible train+validation only"
        assert not model["holdout_used"] and not model["new_evaluation_metrics_computed"]

def test_refit_rejects_holdout_before_estimator_fit(directory,monkeypatch):
    from sklearn.linear_model import LogisticRegression
    frame,enrollment,predecessor,bundle=synthetic_input()
    enrollment["members"][0]["split"]="holdout"
    def never_fit(*args,**kwargs): pytest.fail("Holdout reached refit")
    monkeypatch.setattr(LogisticRegression,"fit",never_fit)
    with pytest.raises(PermissionError,match="Holdout"):
        stage10.fit_refit_models(frame,enrollment,predecessor,bundle,directory)

def test_refit_requires_timestamps_strictly_before_holdout(directory):
    frame,enrollment,predecessor,bundle=synthetic_input()
    enrollment["members"][0]["gameStartTimestamp"]=enrollment["temporal_split"]["holdout_boundary_ms"]
    with pytest.raises(PermissionError,match="holdout boundary"):
        stage10.fit_refit_models(frame,enrollment,predecessor,bundle,directory)

def test_refit_requires_exact_accepted_eligible_count(directory):
    frame,enrollment,predecessor,bundle=synthetic_input()
    frame.loc[0,"eligible_10m"]=False
    with pytest.raises(ValueError,match="Eligible refit count"):
        stage10.fit_refit_models(frame,enrollment,predecessor,bundle,directory)

def test_feature_checksum_is_checked_before_parquet_decode(directory):
    frame,enrollment,_,_=synthetic_input()
    path=directory/"pipeline/features/part-000000.parquet"
    path.parent.mkdir(parents=True)
    pq.write_table(pa.Table.from_pandas(frame,preserve_index=False),path)
    completion={"evidence_bindings":[record(path)],"actual_real_matches_processed":380}
    assert len(stage10.load_development_features(completion,enrollment))==380
    path.write_bytes(b"corrupted")
    with pytest.raises(ValueError,match="checksum"):
        stage10.load_development_features(completion,enrollment)

