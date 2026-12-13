"""Metadata-only final freeze and audited transition tests."""
from copy import deepcopy
import pytest
from lol_analytics.training_v2 import stage11,stage12

def payload_inputs():
    stage=dict(status="stage_11_complete",gate_checks={"all":True},
        cohort_accounting=dict(enrolled_holdout=100,coverage_excluded=1,processed=99))
    evaluation=dict(model_fit_count=0,holdout_v1_payload_decoded=False,event_source={"dataset":"fixture"},
        enrollment={"path":"fixture","sha256":"fixture"},models={"fixture":{"metrics":{"roc_auc":0.75}}},
        paired_horizon_comparison={"matches":70},bootstrap={"iterations":2000},
        population_verification={"missing_columns":[]},holdout_plan={"path":"plan"},
        preparation={"quality":{"counts":{"matches_written":99}}})
    release=dict(status="holdout_release_completed",release_count=1,post_release_tuning=False)
    return stage,evaluation,release

def test_final_freeze_copies_metrics_without_prediction_reads(monkeypatch):
    stage,evaluation,release=payload_inputs()
    def never(*a,**k):pytest.fail("Pure final freeze attempted I/O")
    monkeypatch.setattr(stage12,"read_json",never)
    result=stage12.final_payload(stage,evaluation,release)
    assert result["models"]==evaluation["models"]
    assert not result["metrics_recomputed"] and not result["predictions_recomputed"]
    assert result["status"]=="final_holdout_consumed" and result["new_fit_count"]==0

@pytest.mark.parametrize("kind",["incomplete","twice","tuning","fit","v1","gate"])
def test_final_freeze_rejects_unfinished_or_tuned_release(kind):
    stage,evaluation,release=payload_inputs()
    if kind=="incomplete":release["status"]="started"
    if kind=="twice":release["release_count"]=2
    if kind=="tuning":release["post_release_tuning"]=True
    if kind=="fit":evaluation["model_fit_count"]=1
    if kind=="v1":evaluation["holdout_v1_payload_decoded"]=True
    if kind=="gate":stage["gate_checks"]["all"]=False
    with pytest.raises(PermissionError):stage12.final_payload(stage,evaluation,release)

def test_transition_allows_only_documented_lifecycle_changes():
    previous={p:"old" for p in stage11.CHANGES}
    previous["stable"]="fixed"
    current={p:"new" for p in stage11.CHANGES};current["stable"]="fixed"
    current.update({p:"addition" for p in stage11.ADDITIONS})
    transition={"changes":{p:{"before":"old","after":"new"} for p in stage11.CHANGES}}
    stage11.validate_transition(previous,current,transition)
    for path in ("stable","unknown"):
        changed=deepcopy(current);changed[path]="unexpected"
        with pytest.raises(ValueError):stage11.validate_transition(previous,changed,transition)
    changed=deepcopy(transition);changed["changes"][next(iter(stage11.CHANGES))]["after"]="wrong"
    with pytest.raises(ValueError):stage11.validate_transition(previous,current,changed)
