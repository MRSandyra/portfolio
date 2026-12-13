"""Identical-pipeline baseline versus augmented training, then one paired release."""
import datetime
import math
import warnings
from .common import *
from .pipeline import prepare_features,load_features
from lol_analytics.training_v2.stage11 import metric_values,stratified_intervals

def choose(candidates):
    remaining=list(candidates)
    for key,lower in (("log_loss",True),("brier_score",True),("roc_auc",False)):
        best=(min if lower else max)(r["metrics"][key] for r in remaining)
        remaining=[r for r in remaining if abs(r["metrics"][key]-best)<=1e-12]
    return min(remaining,key=lambda r:r["C"])

def fit_pipeline(rows,names,C):
    import numpy as np
    from sklearn.impute import SimpleImputer
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.exceptions import ConvergenceWarning
    x=rows[names].astype(float);y=rows["win"].astype(int)
    if len(rows)<200 or set(y)!={0,1} or x.isna().all().any() or np.isinf(x.to_numpy()).any():
        raise ValueError("Invalid/insufficient eligible fit data")
    pipeline=make_pipeline(SimpleImputer(strategy="median"),StandardScaler(),
        LogisticRegression(C=C,solver="lbfgs",max_iter=2000,tol=1e-4,random_state=42,class_weight=None))
    with warnings.catch_warnings():
        warnings.simplefilter("error",ConvergenceWarning)
        pipeline.fit(x,y)
    if pipeline[-1].n_iter_.max()>=2000:raise ValueError("Classifier did not converge")
    return pipeline

def validate_development(frame,protocol):
    p=protocol["membership"];old=set(p["original_ids"]);extra=set(p["additional"]["ids"])
    if len(old)!=2000 or old&extra or old&set(p["protected_ids"]) or extra&set(p["protected_ids"]):
        raise PermissionError("Invalid baseline or augmented membership")
    if frame["matchId"].duplicated().any() or set(frame["matchId"])!=old|extra:
        raise ValueError("Prepared training IDs differ from old-plus-new cohort")
    expected=dict(p["original_timestamps"],**p["additional_timestamps"])
    if any(expected[r["matchId"]]!=r["game_start_timestamp_ms"] for r in frame[["matchId","game_start_timestamp_ms"]].to_dict("records")):
        raise ValueError("Prepared training timestamps differ")
    if frame["game_start_timestamp_ms"].max()>=p["eval_earliest_ms"]:
        raise PermissionError("Training must strictly precede evaluation")
    for f in protocol["selection_folds"]:
        training=set(f["train_original_ids"])|set(f["train_additional_ids"]);validation=set(f["validation_ids"])
        if training&validation or not validation<=old or any(expected[i]>=f["validation_start_ms"] for i in training):
            raise PermissionError("Temporal validation leakage")
    return old,extra

def train_models(frame,protocol,contract,directory,control=None):
    import joblib
    import numpy as np
    from lol_analytics.training_v2.streaming import _control
    original,extra=validate_development(frame,protocol);results={}
    for model_key,c in contract["models"].items():
        horizon=c["horizon_minutes"];names=c["required_features"]
        if any(c["features"][n]["available_at_ms"]>horizon*60000 for n in names):raise PermissionError("Future feature")
        eligible=frame.loc[frame[f"eligible_{horizon}m"]].set_index("matchId",drop=False)
        if not eligible["valid_match"].all() or not eligible["win"].isin([0,1]).all():raise ValueError("Invalid eligible labels")
        common=[sorted(set(f["validation_ids"])&set(eligible.index)) for f in protocol["selection_folds"]]
        if any(len(ids)<50 for ids in common):raise ValueError("Insufficient common eligible validation")
        results[model_key]={}
        for arm in ("baseline","augmented"):
            candidates=[]
            for C in protocol["candidate_C"]:
                truth=[];probs=[];counts=[]
                for fold,validation_ids in zip(protocol["selection_folds"],common):
                    if _control(Path(control) if control else None)=="checkpoint_and_stop":raise RuntimeError("Training stopped")
                    ids=set(fold["train_original_ids"])
                    if arm=="augmented":ids.update(fold["train_additional_ids"])
                    ids=sorted(ids&set(eligible.index))
                    if set(ids)&set(validation_ids):raise PermissionError("Validation fit overlap")
                    training=eligible.loc[ids];validation=eligible.loc[validation_ids]
                    pipe=fit_pipeline(training,names,C)
                    predicted=pipe.predict_proba(validation[names].astype(float))[:,1]
                    truth.extend(validation["win"].astype(int).tolist());probs.extend(predicted.tolist())
                    counts.append(dict(train=len(training),validation=len(validation),validation_ids_sha256=hashlib.sha256(canonical_json(validation_ids).encode()).hexdigest()))
                candidates.append(dict(C=C,metrics=metric_values(truth,probs),fold_counts=counts))
            selected=choose(candidates)
            final_ids=sorted((original if arm=="baseline" else original|extra)&set(eligible.index))
            rows=eligible.loc[final_ids]
            pipe=fit_pipeline(rows,names,selected["C"])
            digest=hashlib.sha256(canonical_json(final_ids).encode()).hexdigest()
            artifact=directory/f"{model_key}-{arm}.joblib"
            fitted=dict(pipeline=pipe,features=names,arm=arm,model_key=model_key,C=selected["C"],
                fit_ids_sha256=digest,fit_count=len(rows),fit_max_start_ms=int(rows["game_start_timestamp_ms"].max()),
                threshold=0.5,calibration=None,protocol_sha256=sha256_file(PROJECT_ROOT/"data/manifests/v3/experiment-protocol.json"))
            joblib.dump(fitted,artifact)
            loaded=joblib.load(artifact);sample=rows[names].astype(float).iloc[:16]
            if not np.allclose(pipe.predict_proba(sample),loaded["pipeline"].predict_proba(sample),rtol=0,atol=1e-12):raise ValueError("Bundle reload changed predictions")
            results[model_key][arm]=dict(C=selected["C"],features=names,eligible_fit_matches=len(rows),
                original_eligible=len(set(final_ids)&original),additional_eligible=len(set(final_ids)&extra),
                fit_ids_sha256=digest,fit_max_start_ms=fitted["fit_max_start_ms"],artifact=record(artifact),
                candidates=candidates,validation_matches=sum(map(len,common)),threshold=0.5,calibration=None,
                serialization_equivalent=True,final_fit_count=1,candidate_fit_count=len(candidates)*len(common))
        for a,b in zip(results[model_key]["baseline"]["candidates"],results[model_key]["augmented"]["candidates"]):
            if [f["validation_ids_sha256"] for f in a["fold_counts"]]!=[f["validation_ids_sha256"] for f in b["fold_counts"]]:
                raise ValueError("The two arms used different validation cohorts")
    return results

def train(root,control=None):
    ensure_unreleased();root=output_path(root);p=load_protocol()
    guard=Audit();guard.install()
    tests=read_json(root/"tests.json")
    if tests["status"]!="passed" or tests["code_fingerprints"]!=fingerprints():raise PermissionError("Current implementation is not tested")
    d=read_json(root/"development.json");frame=load_features(d)
    contract=read_json(binding(p["feature_contract"]))
    directory=root/"models";directory.mkdir(exist_ok=False)
    code=fingerprints()
    models=train_models(frame,p,contract,directory,control)
    ensure_unreleased();check_snapshot(read_json(root/"bootstrap.json")["protected_snapshot"])
    if code!=fingerprints() or guard.violation_count:raise RuntimeError("Code stability or training I/O audit failed")
    result=dict(schema_version=1,status="trained_and_frozen",models=models,
        protocol=record(PROJECT_ROOT/"data/manifests/v3/experiment-protocol.json"),
        development=record(root/"development.json"),tests=record(root/"tests.json"),
        original_source_matches=2000,additional_source_matches=len(p["membership"]["additional"]["ids"]),
        code_fingerprints=code,holdout_used=False,io_audit=guard.report())
    atomic_json(root/"training.json",result)
    progress(root,"models_frozen",fits=sum(m["candidate_fit_count"]+m["final_fit_count"] for h in models.values() for m in h.values()))
    return result

def start_release(folder,details):
    ensure_unreleased(folder)
    path=Path(folder)/"release-started.json"
    value=dict(details,status="started",release_count=1,post_release_tuning=False,
        started_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    with path.open("x",encoding="utf-8",newline="\n") as out:
        out.write(canonical_json(value)+"\n");out.flush();os.fsync(out.fileno())
    return record(path)

def active_release(started):
    if started["path"]!="data/manifests/v3/release-started.json":raise PermissionError("Noncanonical release marker")
    ledger=read_json(binding(started))
    if ledger["status"]!="started" or ledger["release_count"]!=1:raise PermissionError("Invalid release state")
    if (PROJECT_ROOT/"data/manifests/v3/release-completed.json").exists():raise PermissionError("Evaluation already consumed")
    binding(ledger["protocol"]);binding(ledger["training"]);binding(ledger["tests"])
    if ledger["code_fingerprints"]!=fingerprints():raise ValueError("Release implementation changed")
    return ledger

def evaluate_frame(frame,protocol,training,contract,directory,control=None):
    import joblib
    import numpy as np
    import pandas as pd
    p=protocol["membership"];expected=set(p["evaluation"]["ids"])
    if frame["matchId"].duplicated().any() or set(frame["matchId"])!=expected:raise PermissionError("Evaluation cohort changed")
    if expected & (set(p["original_ids"])|set(p["additional"]["ids"])|set(p["protected_ids"])):raise PermissionError("Evaluation role overlap")
    if any(r["game_start_timestamp_ms"]!=p["evaluation_timestamps"][r["matchId"]] or r["game_start_timestamp_ms"]<=p["training_max_start_ms"] for r in frame[["matchId","game_start_timestamp_ms"]].to_dict("records")):
        raise PermissionError("Evaluation is not strictly future")
    settings=protocol["bootstrap_settings"];results={}
    for key,c in contract["models"].items():
        h=c["horizon_minutes"];names=c["required_features"]
        rows=frame.loc[frame[f"eligible_{h}m"]].sort_values("matchId")
        if len(rows)<100 or set(rows["win"])!={0,1} or not rows["valid_match"].all():raise ValueError("Insufficient eligible final evaluation")
        y=rows["win"].astype(int).to_numpy();predictions={};arms={}
        for arm in ("baseline","augmented"):
            m=training["models"][key][arm];fitted=joblib.load(binding(m["artifact"]))
            if fitted["arm"]!=arm or fitted["model_key"]!=key or fitted["features"]!=names or fitted["C"]!=m["C"] or fitted["fit_ids_sha256"]!=m["fit_ids_sha256"] or fitted["threshold"]!=0.5 or fitted["calibration"] is not None or fitted["protocol_sha256"]!=sha256_file(PROJECT_ROOT/"data/manifests/v3/experiment-protocol.json"):
                raise ValueError("Frozen inference bundle metadata changed")
            if list(fitted["pipeline"][-1].classes_)!=[0,1] or fitted["fit_max_start_ms"]>=int(rows["game_start_timestamp_ms"].min()):
                raise ValueError("Invalid inference classes or temporal fit boundary")
            probability=fitted["pipeline"].predict_proba(rows[names].astype(float))[:,1]
            metrics=metric_values(y,probability)
            path=directory/f"predictions-{key}-{arm}.parquet"
            pd.DataFrame(dict(matchId=rows["matchId"].to_numpy(),win=y,probability=probability)).to_parquet(path,index=False)
            predictions[arm]=probability
            arms[arm]=dict(metrics=metrics,intervals=stratified_intervals(y,probability,settings,control=Path(control) if control else None),
                predictions=record(path),model=m["artifact"],eligible_fit_matches=m["eligible_fit_matches"],
                original_eligible=m["original_eligible"],additional_eligible=m["additional_eligible"],
                selected_C=m["C"],predict_proba_calls=1,fit_count=0)
        delta=stratified_intervals(y,predictions["augmented"],settings,
            comparator=predictions["baseline"],control=Path(control) if control else None)
        results[key]=dict(eligible_evaluation_matches=len(rows),
            evaluation_ids_sha256=hashlib.sha256(canonical_json(rows["matchId"].tolist()).encode()).hexdigest(),
            class_counts={str(int(k)):int(v) for k,v in rows["win"].value_counts().items()},
            arms=arms,paired_differences_augmented_minus_baseline=delta)
    return results

def release(root,control=None):
    ensure_unreleased();root=output_path(root);p=load_protocol()
    training=read_json(root/"training.json");tests=read_json(root/"tests.json")
    code=fingerprints()
    if training["code_fingerprints"]!=code or tests["code_fingerprints"]!=code or tests["status"]!="passed":
        raise PermissionError("Untested or changed trained implementation")
    binding(training["development"])
    prior=read_json(root/"resources-train/run-summary.json")
    if prior["status"]!="completed" or not prior["native_job_limit_verified"]:raise PermissionError("Training memory supervision not accepted")
    for horizon in training["models"].values():
        for m in horizon.values():binding(m["artifact"])
    started=start_release(PROJECT_ROOT/"data/manifests/v3",dict(
        protocol=record(PROJECT_ROOT/"data/manifests/v3/experiment-protocol.json"),training=record(root/"training.json"),
        tests=record(root/"tests.json"),code_fingerprints=code,experiment_directory=root.relative_to(PROJECT_ROOT).as_posix()))
    features=prepare_features(root,evaluation=True,control=control,release_check=lambda:active_release(started))
    frame=load_features(features);contract=read_json(binding(p["feature_contract"]))
    directory=root/"evaluation-results";directory.mkdir()
    results=evaluate_frame(frame,p,training,contract,directory,control)
    active_release(started);check_snapshot(read_json(root/"bootstrap.json")["protected_snapshot"])
    if code!=fingerprints():raise ValueError("Code changed during final evaluation")
    result=dict(schema_version=1,status="evaluation_complete_pending_supervisor",models=results,
        release_started=started,training=record(root/"training.json"),features=record(root/"evaluation-features.json"),
        protocol=record(PROJECT_ROOT/"data/manifests/v3/experiment-protocol.json"),
        tests=record(root/"tests.json"),code_fingerprints=code,refits=0,release_count=1,post_release_tuning=False)
    atomic_json(root/"evaluation.json",result)
    progress(root,"evaluation_complete",eligible={k:v["eligible_evaluation_matches"] for k,v in results.items()})
    return result
