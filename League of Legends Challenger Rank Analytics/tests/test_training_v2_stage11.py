"""Generated-only tests for one-time release, source isolation and inference."""
from copy import deepcopy
from collections import Counter
import uuid
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from lol_analytics.training_v2 import stage11,enrollment as enrollment_module
from lol_analytics.training_v2.governance import PROJECT_ROOT,load_bundle
from lol_analytics.training_v2.source_index import record
from lol_analytics.training_v2.streaming import atomic_json,extract_match


@pytest.fixture
def directory():
    path=PROJECT_ROOT/"artifacts/training-v2"/("stage11-tests-"+uuid.uuid4().hex)
    path.mkdir()
    return path


def test_release_start_is_exclusive_and_blocks_incomplete_retry(directory):
    started=stage11.create_start_ledger(directory,dict(test_only=True))
    assert (directory/"holdout-release-started.json").exists()
    assert not (directory/"holdout-release-completed.json").exists()
    assert stage11.read_json(stage11.check_binding(started))["release_count"]==1
    with pytest.raises(PermissionError,match="blind restart"):
        stage11.create_start_ledger(directory,dict(test_only=True))


@pytest.mark.parametrize("marker",stage11.MARKERS[1:])
def test_any_prior_completion_or_partial_marker_blocks_release(directory,marker):
    (directory/marker).write_text("{",encoding="utf-8")
    with pytest.raises(PermissionError):
        stage11.create_start_ledger(directory,{})


def test_plan_excludes_whole_match_if_any_occurrence_shares_protected_group():
    enrolled=dict(members=[dict(matchId=i,split=s) for i,s in
        [("d","train"),("h1","holdout"),("h2","holdout")]],excluded_v1_asia_ids=["v1"])
    indexes=[dict(row_groups=[dict(row_group=0,identities={"d":1,"h1":2}),
        dict(row_group=1,identities={"h2":3}),dict(row_group=2,identities={"h2":4,"v1":1})])]
    p=stage11.derive_holdout_plan(enrolled,indexes,[{"fixture":"index"}])
    assert p["ids"]==["h1"] and p["coverage_excluded_ids"]==["h2"]
    assert p["expected_rows"]=={"h1":2} and p["plan"][0]["row_groups"]==[0]


def test_protected_group_rejected_before_payload():
    stage11.check_group(Counter({"h":2}),{"h":2},{"h"})
    with pytest.raises(PermissionError):
        stage11.check_group(Counter({"h":2,"v1":1}),{"h":2,"v1":1},{"h"})
    with pytest.raises(PermissionError):
        stage11.check_group(Counter({"h":3}),{"h":2},{"h"})


def test_payload_read_requires_canonical_ledger_before_source_lookup(directory):
    with pytest.raises(PermissionError,match="canonical"):
        stage11.check_active_release({"path":"fake","sha256":"none"},{},{})


def test_metrics_match_sklearn_with_ties_and_probability_edges():
    from lol_analytics.training_v2.stage9 import probability_metrics
    y=np.array([0,1,0,1,0,1])
    p=np.array([0,1,0.5,0.5,0.2,0.8])
    actual=stage11.metric_values(y,p)
    for key,value in probability_metrics(y,p).items():
        assert actual[key]==pytest.approx(value,abs=1e-12)


@pytest.mark.parametrize("truth,prob",[
    ([0,0],[0.1,0.2]),([0,1],[0.1,np.nan]),([0,1],[0.1,1.1]),([0,1],[0.1])])
def test_invalid_metrics_are_rejected(truth,prob):
    with pytest.raises(ValueError):stage11.metric_values(truth,prob)


def test_stratified_bootstrap_is_deterministic_and_paired():
    settings=dict(iterations=20,confidence=0.95,random_state=42)
    y=np.array([0,1]*12);p=np.linspace(0.1,0.9,24)
    first=stage11.stratified_intervals(y,p,settings)
    assert first==stage11.stratified_intervals(y,p,settings)
    paired=stage11.stratified_intervals(y,p,settings,comparator=p)
    assert all(v["estimate"]==v["lower"]==v["upper"]==0 for v in paired.values())
    assert all(v["iterations"]==20 for v in first.values())


def test_post_release_development_admission_is_locked(directory,monkeypatch):
    monkeypatch.setattr(enrollment_module,"PROJECT_ROOT",directory)
    folder=directory/"data/manifests/v2";folder.mkdir(parents=True)
    (folder/"holdout-release-started.json").write_text("{",encoding="utf-8")
    with pytest.raises(PermissionError,match="Post-release"):
        enrollment_module.verify_enrollment(directory/"never-opened.json",
            "historical_asia_unseen_v2","run_pipeline",load_bundle())


def test_holdout_frame_rejects_development_and_timestamp_changes():
    frame=pd.DataFrame([dict(matchId="h",game_start_timestamp_ms=100)])
    plan={"ids":["h"]}
    enrolled=dict(members=[dict(matchId="h",split="holdout",gameStartTimestamp=100)],
                  temporal_split={"holdout_boundary_ms":100})
    stage11.validate_holdout_frame(frame,enrolled,plan)
    for field,value in [("split","train"),("gameStartTimestamp",99)]:
        changed=deepcopy(enrolled);changed["members"][0][field]=value
        with pytest.raises(PermissionError):stage11.validate_holdout_frame(frame,changed,plan)


def synthetic_events(identity,win):
    result=[]
    for ts in (600000,1200000):
        r=dict(matchId=identity,eventId=ts,gameStartTimestamp=1742000000000,
            gameVersion="fixture",region="fixture",timestamp=ts,type="STATE_SNAPSHOT")
        for slot in range(1,11):
            for prefix in ("totalGold","xp","minionsKilled","jungleMinionsKilled","level"):
                r[f"{prefix}_{slot}"]=10 if slot<=5 else 8
        result.append(r)
    result.append(dict(matchId=identity,eventId=1800000,gameStartTimestamp=1742000000000,
        gameVersion="fixture",region="fixture",timestamp=1800000,type="GAME_END",winningTeam=100 if win else 200))
    return result


def test_holdout_adapter_uses_same_extractor_and_filters_context(directory,monkeypatch):
    events=synthetic_events("h0",0)+synthetic_events("h1",1)+synthetic_events("d",0)
    source=directory/"generated.parquet"
    pq.write_table(pa.Table.from_pylist([stage11.project_row(r) for r in events]),source)
    index_path=directory/"index.json"
    atomic_json(index_path,dict(cache=record(source),row_groups=[dict(row_group=0,identities={"h0":3,"h1":3,"d":3})]))
    enrolled=dict(members=[dict(matchId=i,gameStartTimestamp=1742000000000,split=s)
        for i,s in [("h0","holdout"),("h1","holdout"),("d","train")]],excluded_v1_asia_ids=[])
    plan=stage11.derive_holdout_plan(enrolled,[stage11.read_json(index_path)],[record(index_path)])
    plan_path=directory/"plan.json";atomic_json(plan_path,plan)
    enrollment_path=directory/"enrollment.json";atomic_json(enrollment_path,enrolled)
    monkeypatch.setattr(stage11,"check_active_release",lambda *a:{"test_only":True})
    result=stage11.prepare_holdout(plan,enrolled,{},record(plan_path),record(enrollment_path),
        directory,directory/"control.json",load_bundle()["contract"])
    actual=pq.read_table(stage11.check_binding(result["feature_parts"][0])).to_pylist()
    expected=[extract_match(i,iter([e for e in events if e["matchId"]==i]),load_bundle()["contract"],coverage_complete=True) for i in ("h0","h1")]
    assert actual==expected
    assert result["selected_event_rows"]==6 and result["payload_rows_decoded"]==9
    assert result["quality"]["counts"]["matches_written"]==2


def test_fixed_inference_uses_transform_only_and_one_call_per_model(directory,monkeypatch):
    import joblib
    from sklearn.impute import SimpleImputer
    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import make_pipeline
    from sklearn.linear_model import LogisticRegression
    bundle=load_bundle()
    bundle=deepcopy(bundle);bundle["protocol"]["evaluation"]["bootstrap"]["iterations"]=5
    names=bundle["contract"]["models"]["mid_20m"]["required_features"]
    frame=pd.DataFrame([dict(matchId=f"h-{i:03d}",game_start_timestamp_ms=1742000000100,
        win=i%2,valid_match=True,eligible_10m=True,eligible_20m=i<50,
        **{n:float(i%2)+(i%7)*0.1 for n in names}) for i in range(60)])
    enrolled=dict(cohort_key="fixture",members=[dict(matchId=i,split="holdout",gameStartTimestamp=1742000000100) for i in frame["matchId"]],
        temporal_split={"holdout_boundary_ms":1742000000000})
    previous={"models":{}}
    for key,c in bundle["contract"]["models"].items():
        features=c["required_features"];x=frame[features]
        pp=make_pipeline(SimpleImputer(strategy="median"),StandardScaler())
        lr=LogisticRegression(C=0.1).fit(pp.fit_transform(x),frame["win"])
        fitted=dict(model_key=key,features=features,selected_C=0.1,classifier=lr,preprocessing=pp,
            cohort_key="fixture",fit_membership_sha256="synthetic-fit",holdout_boundary_ms=1742000000000,
            calibration=None,decision_threshold=0.5,final_refit_performed=True)
        path=directory/(key+".joblib");joblib.dump(fitted,path)
        previous["models"][key]=dict(features=features,selected_C=0.1,fit_membership_sha256="synthetic-fit",artifact=record(path))
    def nofit(*a,**k):pytest.fail("Evaluation attempted estimator fit")
    for cls in (LogisticRegression,SimpleImputer,StandardScaler):monkeypatch.setattr(cls,"fit",nofit)
    calls=[];original=LogisticRegression.predict_proba
    def predict(self,x):calls.append(len(x));return original(self,x)
    monkeypatch.setattr(LogisticRegression,"predict_proba",predict)
    models,paired=stage11.evaluate(frame,enrolled,{"ids":frame["matchId"].tolist()},previous,bundle,directory,None)
    assert calls==[60,50] and paired["matches"]==50
    assert all(m["fit_count"]==0 and m["predict_proba_calls"]==1 for m in models.values())
