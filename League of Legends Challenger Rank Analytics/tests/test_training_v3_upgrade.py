"""Synthetic old-plus-new controls, cohort guards and inference-only release."""
from copy import deepcopy
import uuid
import numpy as np
import pandas as pd
import pytest
from lol_analytics.training_v2.governance import PROJECT_ROOT,load_bundle
from lol_analytics.training_v2.features import extract_match
from lol_analytics.training_v2.streaming import Spool
from lol_analytics.training_v3 import common,pipeline,source,experiment,audit

@pytest.fixture
def directory():
    p=PROJECT_ROOT/"artifacts/training-v3"/("synthetic-tests-"+uuid.uuid4().hex);p.mkdir(parents=True)
    return p

def generated():
    contract=load_bundle()["contract"];names=contract["models"]["mid_20m"]["required_features"]
    rng=np.random.default_rng(42);base=1742000000000
    original=[f"old-{i:04d}" for i in range(2000)];extra=[f"new-{i:04d}" for i in range(200)]
    old_times={i:base+n for n,i in enumerate(original)}
    new_times={i:base+n*10 for n,i in enumerate(extra)}
    rows=[]
    for n,i in enumerate(original+extra):
        y=n%2
        rows.append(dict(matchId=i,game_start_timestamp_ms=(old_times|new_times)[i],
            win=y,valid_match=True,eligible_10m=True,eligible_20m=True,
            **{name:float(y)+float(rng.normal(0,0.3)) for name in names}))
    folds=[]
    for n,start in enumerate((base+1100,base+1400,base+1700)):
        end=(base+1400,base+1700,base+2000)[n]
        folds.append(dict(train_original_ids=[i for i,t in old_times.items() if t<start],
            train_additional_ids=[i for i,t in new_times.items() if t<start],
            validation_ids=[i for i,t in old_times.items() if start<=t<end],validation_start_ms=start,validation_end_ms=end))
    p=dict(membership=dict(original_ids=original,original_timestamps=old_times,
        additional={"ids":extra},additional_timestamps=new_times,protected_ids=["protected"],
        training_max_start_ms=base+1999,eval_earliest_ms=base+3000),
        selection_folds=folds,candidate_C=[0.01,0.1],
        bootstrap_settings=dict(iterations=5,confidence=0.95,random_state=42))
    return pd.DataFrame(rows),p,contract

def test_original_2000_and_additional_are_a_union_without_role_overlap():
    f,p,_=generated();old,new=experiment.validate_development(f,p)
    assert len(old)==2000 and len(old|new)==2200 and not old&new

@pytest.mark.parametrize("kind",["duplicate","overlap","protected","late_fit","validation_overlap"])
def test_invalid_cohort_or_temporal_leakage_rejected(kind):
    f,p,_=generated()
    if kind=="duplicate":f=pd.concat([f,f.iloc[:1]],ignore_index=True)
    if kind=="overlap":p["membership"]["additional"]["ids"][0]=p["membership"]["original_ids"][0]
    if kind=="protected":p["membership"]["protected_ids"].append(p["membership"]["original_ids"][0])
    if kind=="late_fit":p["membership"]["eval_earliest_ms"]=1742000000100
    if kind=="validation_overlap":p["selection_folds"][0]["train_original_ids"].append(p["selection_folds"][0]["validation_ids"][0])
    with pytest.raises((ValueError,PermissionError)):experiment.validate_development(f,p)

def test_legacy_identity_reader_rejects_outcome_columns_before_open():
    guard=common.Audit()
    with pytest.raises(PermissionError,match="identity/time"):
        common.legacy_ids("not-opened.json",guard,columns=("matchId","winningTeam"))
    assert guard.identity_path is None

def test_legacy_payload_reuse_refuses_protected_holdout():
    guard=common.Audit()
    with pytest.raises(PermissionError,match="original Americas"):
        with guard.development_scope(PROJECT_ROOT/"data/raw/events_europe_future_500.parquet"):
            pytest.fail("Protected payload scope opened")
    assert guard.identity_path is None

def events():
    result=[]
    for timestamp in (600000,1200000):
        row=dict(matchId="synthetic",eventId=timestamp,timestamp=timestamp,type="STATE_SNAPSHOT",
            gameStartTimestamp=1742000000000,gameVersion="fixture",region="fixture")
        for slot in range(1,11):
            for prefix in ("totalGold","xp","minionsKilled","jungleMinionsKilled","level"):
                row[f"{prefix}_{slot}"]=10 if slot<=5 else 8
        result.append(row)
    result.append(dict(matchId="synthetic",eventId=1800000,timestamp=1800000,type="GAME_END",
        winningTeam=100,gameStartTimestamp=1742000000000,gameVersion="fixture",region="fixture"))
    return result

def test_compact_spool_preserves_frozen_feature_oracle_and_deduplication(directory):
    normal=Spool(directory/"normal.sqlite",{"synthetic_only":True},resume=False)
    compact=pipeline.CompactSpool(directory/"compact.sqlite",{"synthetic_only":True},resume=False)
    try:
        for spool in (normal,compact):
            with spool.transaction():spool.ingest(events()+events()[:1])
            assert spool.counts()["unique_events"]==3 and spool.counts()["duplicate_events"]==1
        contract=load_bundle()["contract"]
        left=extract_match("synthetic",normal.events("synthetic"),contract,coverage_complete=True)
        right=extract_match("synthetic",compact.events("synthetic"),contract,coverage_complete=True)
        assert left==right and right["eligible_10m"] and right["eligible_20m"]
    finally:normal.close();compact.close()

def test_canonical_game_end_truncation_cannot_change_cutoff_features():
    contract=load_bundle()["contract"];rows=events()
    after=dict(rows[-1],eventId=1900000,timestamp=1900000,type="PAUSE_END",winningTeam=None)
    actual,ignored=pipeline.canonical_extract("synthetic",lambda:iter(rows+[after]),contract)
    expected=extract_match("synthetic",iter(rows),contract,coverage_complete=True)
    assert actual==expected and ignored==1

def test_group_identity_guard_rejects_protected_before_payload():
    pipeline.check_group({"new":3},{"new":3},{"new"})
    with pytest.raises(PermissionError):pipeline.check_group({"new":3,"protected":1},{"new":3,"protected":1},{"new"})

def test_start_ledger_blocks_incomplete_retry(directory):
    started=experiment.start_release(directory,{"synthetic_only":True})
    assert common.binding(started).exists()
    with pytest.raises(PermissionError):experiment.start_release(directory,{})

@pytest.mark.parametrize("name",["release-started.json","release-completed.json","final-results-v3.json"])
def test_any_release_marker_blocks_training(name,directory,monkeypatch):
    folder=directory/"data/manifests/v3";folder.mkdir(parents=True);(folder/name).write_text("{")
    monkeypatch.setattr(common,"PROJECT_ROOT",directory)
    with pytest.raises(PermissionError,match="locked"):experiment.train(directory/"not-opened")

def test_common_temporal_validation_and_final_augmented_membership(directory):
    f,p,c=generated()
    result=experiment.train_models(f,p,c,directory)
    for h in result.values():
        assert h["baseline"]["eligible_fit_matches"]==2000
        assert h["augmented"]["eligible_fit_matches"]==2200
        assert h["baseline"]["additional_eligible"]==0 and h["augmented"]["additional_eligible"]==200
        assert h["baseline"]["candidates"][0]["fold_counts"][0]["validation_ids_sha256"]==h["augmented"]["candidates"][0]["fold_counts"][0]["validation_ids_sha256"]

def test_release_predicts_each_arm_once_on_identical_new_ids_without_fit(directory,monkeypatch):
    from sklearn.pipeline import Pipeline
    f,p,c=generated();models=experiment.train_models(f,p,c,directory)
    names=c["models"]["mid_20m"]["required_features"]
    base=1742000003000
    held=pd.DataFrame([dict(matchId=f"held-{i:03d}",game_start_timestamp_ms=base+i,win=i%2,
        valid_match=True,eligible_10m=True,eligible_20m=True,**{n:float(i%2) for n in names}) for i in range(100)])
    p["membership"]["evaluation"]={"ids":held["matchId"].tolist()}
    p["membership"]["evaluation_timestamps"]={r["matchId"]:r["game_start_timestamp_ms"] for r in held.to_dict("records")}
    def forbidden(*a,**k):pytest.fail("Evaluation attempted fit")
    monkeypatch.setattr(Pipeline,"fit",forbidden)
    original=Pipeline.predict_proba;calls=[]
    def predict(self,x):calls.append(list(x.index));return original(self,x)
    monkeypatch.setattr(Pipeline,"predict_proba",predict)
    result=experiment.evaluate_frame(held,p,{"models":models},c,directory)
    assert len(calls)==4 and all(len(x)==100 for x in calls)
    assert all(h["eligible_evaluation_matches"]==100 for h in result.values())
    assert all(a["predict_proba_calls"]==1 and a["fit_count"]==0 for h in result.values() for a in h["arms"].values())

@pytest.mark.parametrize("lower,upper,expected",[
    (0.01,0.03,"established_conditional_early_auc_improvement"),
    (-0.03,-0.01,"established_conditional_early_auc_degradation"),
    (-0.01,0.02,"early_auc_improvement_not_established"),
    (0,0.02,"early_auc_improvement_not_established")])
def test_primary_upgrade_claim_follows_preregistered_paired_interval(lower,upper,expected):
    d={"models":{"early_10m":{"paired_differences_augmented_minus_baseline":{"roc_auc":{"lower":lower,"upper":upper}}}}}
    assert audit.assessment(d)==expected

def test_source_plan_uses_complete_new_ids_and_excludes_protected_groups():
    base=1742000000000;old={f"NA1_old_{i}":base+i for i in range(2000)}
    boot=dict(original_americas_ids=list(old),original_americas_timestamps=old,protected_ids=["EUW1_protected"])
    americas=dict(split="train_region_americas",timestamps=dict(old,NA1_extra=base+500),
        row_groups=[dict(row_group=0,identities={**{i:1 for i in old},"NA1_extra":2})])
    times={f"EUW1_{i}":base+5000+i for i in range(201)}
    groups=[dict(row_group=i,identities={identity:1}) for i,identity in enumerate(times)]
    groups[0]["identities"]["EUW1_protected"]=1
    europe=dict(split="test_region_europe",timestamps=times,row_groups=groups)
    p=source.derive_plans(boot,[americas,europe],[{"fixture":0},{"fixture":1}])
    assert p["additional"]["ids"]==["NA1_extra"] and len(p["evaluation"]["ids"])==200
    assert "EUW1_0" in p["evaluation_coverage_excluded_ids"]

def test_frozen_release_payload_refuses_refits_before_final_copy():
    p={"membership":{"additional":{"ids":[]}}}
    training={"original_source_matches":2000,"additional_source_matches":0}
    value={"refits":1,"release_count":1,"post_release_tuning":False}
    with pytest.raises(PermissionError):audit.final_payload(p,training,value)
