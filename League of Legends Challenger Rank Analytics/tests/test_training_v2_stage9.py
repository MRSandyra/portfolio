"""Synthetic tests for stage-9 admission, model selection and leakage guards."""
from copy import deepcopy
import uuid
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from lol_analytics.training_v2 import stage8, stage9
from lol_analytics.training_v2.governance import PROJECT_ROOT, load_bundle
from lol_analytics.training_v2.source_index import record
from lol_analytics.training_v2.streaming import atomic_json

@pytest.fixture
def directory():
    path=PROJECT_ROOT/"artifacts/training-v2"/("stage9-tests-"+uuid.uuid4().hex)
    path.mkdir()
    return path

def candidate(C,loss=0.4,brier=0.15,auc=0.8):
    return {"C":C,"metrics":{"log_loss":loss,"brier_score":brier,"roc_auc":auc}}

@pytest.mark.parametrize("grid,expected",[
    ([candidate(0.1,loss=0.5),candidate(1,loss=0.4)],1),
    ([candidate(0.1,brier=0.16),candidate(1,brier=0.14)],1),
    ([candidate(0.1,auc=0.8),candidate(1,auc=0.9)],1),
    ([candidate(1),candidate(0.01)],0.01),
    ([candidate(1),candidate(0.1,loss=0.4+0.75e-12),candidate(0.01,loss=0.4+1.5e-12)],0.1),
])
def test_selection_obeys_preregistered_order_and_anchored_tolerance(grid,expected):
    assert stage9.choose_best(grid,1e-12)["C"]==expected
    assert stage9.choose_best(list(reversed(grid)),1e-12)["C"]==expected

def test_code_transition_requires_unchanged_predecessor_and_known_additions():
    previous={"src/lol_analytics/training_v2/features.py":"accepted"}
    current=dict(previous,**{"src/lol_analytics/training_v2/stage9.py":"new"})
    stage9.validate_code_transition(previous,current)
    current["src/lol_analytics/training_v2/features.py"]="changed"
    with pytest.raises(ValueError,match="accepted implementation"):
        stage9.validate_code_transition(previous,current)
    current=dict(previous,**{"src/lol_analytics/training_v2/unknown.py":"new"})
    with pytest.raises(ValueError,match="Unreviewed"):
        stage9.validate_code_transition(previous,current)

def valid_quality():
    return {"status":"completed","phase":"complete","synthetic_only":False,"counts":{
        "rows_seen":10000,"unique_events":9980,"duplicate_events":20,"conflicting_events":0,
        "matches_seen":1200,"matches_written":1200,"matches_pending":0,"valid_matches":1100,
        "invalid_matches":100,"eligible_10m":1050,"excluded_10m":150,"eligible_20m":800,"excluded_20m":400}}

def test_full_development_quality_accepts_exclusions_above_profile_size():
    stage9.validate_quality(valid_quality(),1200,10000)

@pytest.mark.parametrize("field,value",[("matches_pending",1),("rows_seen",9999),("eligible_20m",1100)])
def test_full_development_rejects_bad_accounting(field,value):
    quality=valid_quality()
    quality["counts"][field]=value
    with pytest.raises(ValueError):
        stage9.validate_quality(quality,1200,10000)

def generated_frame():
    bundle=load_bundle()
    names=bundle["contract"]["models"]["mid_20m"]["required_features"]
    members,rows=[],[]
    for index in range(380):
        identity="generated-"+str(index)
        split="train" if index<300 else "validation"
        members.append({"matchId":identity,"split":split})
        value=(1.0 if index%2==0 else 3.0) if split=="train" else 9999.0
        rows.append({"matchId":identity,"valid_match":True,"eligible_10m":True,
            "eligible_20m":True,"win":index%2,**{name:value for name in names}})
    enrollment={"cohort_key":"synthetic-test-only","members":members,
        "stage9_development":{"ids":[r["matchId"] for r in rows]}}
    return pd.DataFrame(rows),enrollment,bundle

def test_full_grid_uses_train_only_preprocessing_and_serializes_selected_models(directory):
    frame,enrollment,bundle=generated_frame()
    result=stage9.fit_development_models(frame,enrollment,bundle,directory)
    assert set(result)=={"early_10m","mid_20m"}
    for model in result.values():
        assert {row["C"] for row in model["candidates"]}=={0.01,0.1,1}
        assert set(model["imputer_statistics"])=={2.0}
        assert set(model["scaler_mean"])=={2.0}
        assert model["training_matches"]==300 and model["validation_matches"]==80
        assert model["serialization_equivalent"] and not model["holdout_used"]
        assert not model["final_refit_performed"]

def test_holdout_is_rejected_before_any_estimator_fit(directory,monkeypatch):
    from sklearn.linear_model import LogisticRegression
    frame,enrollment,bundle=generated_frame()
    enrollment["members"][0]["split"]="holdout"
    def never_fit(*args,**kwargs):
        pytest.fail("Holdout reached estimator fit")
    monkeypatch.setattr(LogisticRegression,"fit",never_fit)
    with pytest.raises(PermissionError,match="Holdout"):
        stage9.fit_development_models(frame,enrollment,bundle,directory)
    assert not list(directory.glob("*.joblib"))

def test_all_missing_training_feature_is_rejected(directory):
    frame,enrollment,bundle=generated_frame()
    frame.loc[:299,"gold_diff_10"]=float("nan")
    with pytest.raises(ValueError,match="All-missing"):
        stage9.fit_development_models(frame,enrollment,bundle,directory)

def test_metrics_cover_probability_endpoints_and_equal_width_bins():
    metrics=stage9.probability_metrics([0,1,0,1],[0.0,1.0,0.0,1.0])
    assert metrics["roc_auc"]==metrics["accuracy_at_0_5"]==1
    assert metrics["brier_score"]==metrics["expected_calibration_error_10_bins"]==0
    assert metrics["log_loss"]<1e-10

def test_registered_stage9_scope_materializes_development_only(directory,monkeypatch):
    source=directory/"generated.parquet"
    pq.write_table(pa.table({"matchId":["train"]*4+["validation"]*4+["holdout"]*4,
        "eventId":list(range(12)),"timestamp":list(range(12)),
        "gameStartTimestamp":[1742000000000]*12,"type":["GENERATED"]*12,
        "winningTeam":[100]*12}),source,row_group_size=4)
    index=directory/"index.json"
    atomic_json(index,{"cache":record(source),"row_groups":[
        {"row_group":i,"identities":{name:4}} for i,name in enumerate(["train","validation","holdout"])]})
    enrollment_path=directory/"synthetic-enrollment.json"
    atomic_json(enrollment_path,{"synthetic_only":True})
    enrollment={"members":[{"matchId":name,"split":name,"gameStartTimestamp":1742000000000}
        for name in ["train","validation","holdout"]],"stage9_development":{
        "ids":["train","validation"],"expected_rows":{"train":4,"validation":4},
        "plan":[{"shard_index":record(index),"row_groups":[0,1]}]}}
    monkeypatch.setattr(stage8,"verify_enrollment",lambda *args,**kwargs:enrollment)
    descriptor=stage8.materialize_profile(enrollment_path,directory/"output",scope="stage9_development")
    assert descriptor["scope"]=="stage9_development"
    assert descriptor["profile_event_rows"]==8
    assert set(pq.read_table(PROJECT_ROOT/descriptor["source"]["path"])["matchId"].to_pylist())=={"train","validation"}

