"""One-time v2 holdout release, inference and conditional prediction uncertainty."""
from __future__ import annotations

from collections import Counter
import datetime
import hashlib
import json
import os
from pathlib import Path
import time

from .auditing import PathAudit
from .enrollment import COHORT_KEY, check_binding, read_json, verify_enrollment
from .governance import PROJECT_ROOT, load_bundle, sha256_file
from .integrity import code_fingerprints
from .source_index import record
from .stage9 import validate_quality
from .streaming import (Spool, _control, atomic_json, canonical_json, commit_part,
                        extract_match, feature_schema, output_path, project_row)
from .features import PROJECTED_COLUMNS

ADDITIONS = {
    "src/lol_analytics/training_v2/stage11.py",
    "src/lol_analytics/training_v2/stage12.py",
    "tests/test_training_v2_stage11.py",
    "tests/test_training_v2_stage12.py",
    "scripts/run_training_v2_stage11.ps1",
    "scripts/stage11_training_v2_worker.ps1",
    "scripts/finalize_training_v2_stages11_12.py",
    "scripts/run_training_v2_finalize.ps1",
    "scripts/finalize_training_v2_worker.ps1",
}
CHANGES = {"src/lol_analytics/training_v2/enrollment.py", "tests/test_training_v2_stage10.py",
           "scripts/TrainingV2.Memory.psm1", "tests/test_training_v2_memory.ps1"}
MARKERS = ("holdout-release-started.json", "holdout-release-completed.json",
           "stage-11-release-started.json", "stage-11-completion.json", "stage-12-completion.json")


def validate_transition(previous, current, transition):
    changes = transition["changes"]
    if set(changes) != CHANGES or set(current) - set(previous) - ADDITIONS:
        raise ValueError("Unreviewed stage 11/12 code transition")
    for path, digest in previous.items():
        if path in changes:
            if changes[path]["before"] != digest or changes[path]["after"] != current.get(path):
                raise ValueError("Audited lifecycle change differs from current code")
        elif current.get(path) != digest:
            raise ValueError("Previously accepted code changed")


def verify_predecessor(path):
    path = Path(path).resolve()
    if path != PROJECT_ROOT / "data/manifests/v2/stage-10-completion.json":
        raise PermissionError("Stage 11 requires the canonical stage-10 completion")
    previous = read_json(path)
    if previous["status"] != "stage_10_complete" or not previous["stage10_completed"] or not all(previous["gate_checks"].values()):
        raise PermissionError("Stage 10 is incomplete")
    if previous["holdout_v1_payload_decoded"] or previous["holdout_v2_payload_decoded"]:
        raise PermissionError("Stage-10 holdout lifecycle is invalid")
    for b in previous["evidence_bindings"] + [previous["report"]]:
        check_binding(b)
    earlier = read_json(check_binding(previous["predecessor"]))
    for b in earlier["evidence_bindings"] + [earlier["report"], earlier["predecessor_acceptance"]]:
        check_binding(b)
    transition_path = PROJECT_ROOT / "data/manifests/v2/stage-11-code-transition.json"
    transition = read_json(transition_path)
    if transition["predecessor"] != record(path):
        raise ValueError("Code transition belongs to a different predecessor")
    validate_transition(previous["tested_code_fingerprints"], code_fingerprints(), transition)
    bundle = load_bundle()
    inference = read_json(check_binding(previous["inference_manifest"]))
    if inference["enrollment"] != previous["enrollment"] or inference["protocol_freeze_sha256"] != bundle["freeze_sha256"]:
        raise ValueError("Inference enrollment or frozen protocol changed")
    if inference["models"] != previous["models"]:
        raise ValueError("Refitted inference model metadata changed")
    return previous, bundle


def derive_holdout_plan(enrollment, indexes, bindings):
    all_ids = {r["matchId"] for r in enrollment["members"]}
    holdout = {r["matchId"] for r in enrollment["members"] if r["split"] == "holdout"}
    counts, locations, groups = Counter(), {}, {}
    for number, shard in enumerate(indexes):
        for group in shard["row_groups"]:
            key = number, group["row_group"]
            if key in groups:
                raise ValueError("Duplicate indexed row group")
            groups[key] = set(group["identities"])
            counts.update(group["identities"])
            for identity in group["identities"]:
                locations.setdefault(identity, []).append(key)
    selected = {i for i in holdout if i in locations and all(groups[k] <= all_ids for k in locations[i])}
    if not selected or selected & set(enrollment["excluded_v1_asia_ids"]):
        raise PermissionError("No complete protected-ID-free holdout coverage")
    planned = []
    for number, shard in enumerate(indexes):
        wanted = [g["row_group"] for g in shard["row_groups"] if set(g["identities"]) & selected]
        if wanted:
            planned.append(dict(shard_index=bindings[number], row_groups=wanted))
    return dict(schema_version=1, ids=sorted(selected),
        expected_rows={i:counts[i] for i in sorted(selected)}, plan=planned,
        enrolled_holdout_matches=len(holdout), coverage_excluded_ids=sorted(holdout-selected),
        coverage_exclusion_reason="Incomplete per-match payload coverage without decoding v1 or unenrolled identities in a shared Parquet row group",
        scope="one-time holdout; enrolled development context may be decoded then filtered",
        metadata_only_plan=True)


def create_start_ledger(folder, details):
    folder = Path(folder)
    if any((folder / name).exists() for name in MARKERS):
        raise PermissionError("Release already started; blind restart or rescore is forbidden")
    path = folder / "holdout-release-started.json"
    value = dict(details, status="holdout_release_started", release_count=1,
                 started_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                 restart_allowed=False, post_release_tuning=False)
    # Exclusive, flushed creation: a partial ledger also blocks another release.
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(canonical_json(value)+"\n")
        stream.flush()
        os.fsync(stream.fileno())
    return record(path)


def check_active_release(started, plan_binding, enrollment_binding):
    if started["path"] != "data/manifests/v2/holdout-release-started.json":
        raise PermissionError("Payload reading requires the canonical release ledger")
    ledger = read_json(check_binding(started))
    if ledger["status"] != "holdout_release_started" or ledger["release_count"] != 1:
        raise PermissionError("Invalid release ledger")
    if ledger["holdout_plan"] != plan_binding or ledger["enrollment"] != enrollment_binding:
        raise PermissionError("Release ledger does not bind this holdout plan")
    if (PROJECT_ROOT / "data/manifests/v2/holdout-release-completed.json").exists():
        raise PermissionError("Completed holdout cannot be decoded again")
    check_binding(plan_binding)
    return ledger


def check_group(actual, indexed, allowed):
    if dict(actual) != indexed or not set(actual) <= allowed:
        raise PermissionError("Payload group contains protected/unregistered IDs or changed coverage")


def prepare_holdout(plan, enrollment, started, plan_binding, enrollment_binding, output, control, contract):
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    directory = output / "pipeline"
    directory.mkdir()
    (directory / "features").mkdir()
    allowed = {r["matchId"] for r in enrollment["members"]}
    timestamps = {r["matchId"]:r["gameStartTimestamp"] for r in enrollment["members"]}
    targets = set(plan["ids"])
    target_array = pa.array(sorted(targets))
    identity = dict(synthetic_only=False, release=started, holdout_plan=plan_binding,
                    protocol_freeze_sha256=load_bundle()["freeze_sha256"])
    spool = Spool(directory / "state.sqlite", identity, resume=False)
    counts, context, groups_read, decoded_rows = Counter(), set(), 0, 0
    try:
        for planned in plan["plan"]:
            shard = read_json(check_binding(planned["shard_index"]))
            cache = check_binding(shard["cache"])
            with pq.ParquetFile(cache, pre_buffer=False, memory_map=False) as parquet:
                columns = [c for c in PROJECTED_COLUMNS if c in parquet.schema_arrow.names]
                indexed = {g["row_group"]:g for g in shard["row_groups"]}
                for number in planned["row_groups"]:
                    check_active_release(started, plan_binding, enrollment_binding)
                    if _control(control) == "checkpoint_and_stop":
                        raise RuntimeError("Release stopped by supervisor; restart remains blocked")
                    actual = Counter(parquet.read_row_group(number, columns=["matchId"], use_threads=False).column(0).to_pylist())
                    check_group(actual, indexed[number]["identities"], allowed)
                    context.update(actual)
                    batch_size = 2500 if _control(control) == "reduce_batch" else 5000
                    for batch in parquet.iter_batches(row_groups=[number], columns=columns, batch_size=batch_size, use_threads=False):
                        if _control(control) == "checkpoint_and_stop":
                            raise RuntimeError("Release stopped during source ingestion")
                        decoded_rows += batch.num_rows
                        table = pa.Table.from_batches([batch])
                        table = table.filter(pc.is_in(table["matchId"], value_set=target_array))
                        ids = table["matchId"].to_pylist()
                        starts = table["gameStartTimestamp"].to_pylist()
                        if any(timestamps[i] != ts for i,ts in zip(ids,starts)):
                            raise ValueError("Holdout timestamp differs from frozen membership")
                        counts.update(ids)
                        with spool.transaction():
                            spool.ingest([project_row(r) for r in table.to_pylist()])
                    groups_read += 1
                    if groups_read % 10 == 0:
                        atomic_json(output / "progress.json", dict(phase="holdout_ingestion", groups=groups_read, events=sum(counts.values())))
            if sha256_file(cache) != shard["cache"]["sha256"]:
                raise ValueError("Source shard changed during the release")
        if dict(counts) != plan["expected_rows"]:
            raise ValueError("Holdout event coverage is missing or duplicated")
        with spool.transaction():
            spool.set("phase", "extract")
        schema = feature_schema(contract)
        while True:
            if _control(control) == "checkpoint_and_stop":
                raise RuntimeError("Release stopped during extraction")
            size = 64 if _control(control) == "reduce_batch" else 128
            pending = spool.db.execute("SELECT match_id,conflict,identity_missing FROM matches WHERE part_id IS NULL ORDER BY match_id LIMIT ?",(size,)).fetchall()
            if not pending:
                break
            rows = [extract_match(i, spool.events(i), contract, coverage_complete=True,
                    input_issues=(["conflicting_duplicate_event"] if conflict else []) +
                                 (["missing_or_invalid_event_identity"] if missing else []))
                    for i,conflict,missing in pending]
            commit_part(spool, directory, rows, schema, lambda _:None)
        with spool.transaction():
            spool.set("phase","complete")
        checkpoint = spool.checkpoint(directory)
        reasons = [dict(zip(("horizon","reason","count"),r)) for r in spool.db.execute("SELECT horizon,reason,count FROM quality ORDER BY horizon,reason")]
        quality = dict(status="completed", phase="complete", synthetic_only=False,
                       counts=checkpoint["counts"], quality_reason_counts=reasons)
        validate_quality(quality,len(targets),sum(plan["expected_rows"].values()))
        parts = [record(directory / "features" / f"part-{n:06d}.parquet") for (n,) in spool.db.execute("SELECT id FROM parts ORDER BY id")]
        atomic_json(directory / "quality-report.json",quality)
        return dict(quality=quality, feature_parts=parts, row_groups_decoded=groups_read,
                    payload_rows_decoded=decoded_rows, context_ids=sorted(context),
                    selected_event_rows=sum(counts.values()))
    finally:
        spool.close()


def metric_values(truth, probability):
    import numpy as np
    from scipy.stats import rankdata
    y, p = np.asarray(truth), np.asarray(probability,dtype=float)
    if y.ndim != 1 or p.ndim != 1 or len(y) != len(p) or not len(y) or set(y.tolist()) != {0,1}:
        raise ValueError("Metrics require aligned binary truth with both classes")
    if not np.isfinite(p).all() or ((p<0)|(p>1)).any():
        raise ValueError("Invalid inference probabilities")
    positive = y==1
    n1, n0 = int(positive.sum()), int((~positive).sum())
    auc = (rankdata(p)[positive].sum()-n1*(n1+1)/2)/(n1*n0)
    clipped=np.clip(p,np.finfo(float).eps,1-np.finfo(float).eps)
    bins=np.minimum((p*10).astype(int),9)
    ece=sum(float((bins==b).mean())*abs(float(p[bins==b].mean())-float(y[bins==b].mean()))
            for b in range(10) if (bins==b).any())
    return dict(roc_auc=float(auc),log_loss=float(-(y*np.log(clipped)+(1-y)*np.log1p(-clipped)).mean()),
        brier_score=float(((p-y)**2).mean()),accuracy_at_0_5=float(((p>=0.5)==y).mean()),
        expected_calibration_error_10_bins=float(ece))


def stratified_intervals(truth, probability, settings, *, comparator=None, control=None):
    import numpy as np
    y,p=np.asarray(truth),np.asarray(probability)
    point=metric_values(y,p)
    if comparator is not None:
        other=metric_values(y,comparator)
        point={k:point[k]-other[k] for k in point}
    random=np.random.default_rng(settings["random_state"])
    classes=[np.flatnonzero(y==label) for label in (0,1)]
    values={k:[] for k in point}
    for iteration in range(settings["iterations"]):
        if iteration%50==0 and _control(control)=="checkpoint_and_stop":
            raise RuntimeError("Supervisor stopped conditional bootstrap")
        indices=np.concatenate([random.choice(c,len(c),replace=True) for c in classes])
        result=metric_values(y[indices],p[indices])
        if comparator is not None:
            other=metric_values(y[indices],np.asarray(comparator)[indices])
            result={k:result[k]-other[k] for k in result}
        for key in values: values[key].append(result[key])
    alpha=(1-settings["confidence"])/2
    return {k:dict(estimate=point[k],lower=float(np.quantile(v,alpha)),
                   upper=float(np.quantile(v,1-alpha)),iterations=settings["iterations"],
                   confidence=settings["confidence"]) for k,v in values.items()}


def validate_holdout_frame(frame, enrollment, plan):
    if frame["matchId"].duplicated().any() or set(frame["matchId"]) != set(plan["ids"]):
        raise PermissionError("Holdout feature IDs differ from the release plan")
    members={r["matchId"]:r for r in enrollment["members"]}
    boundary=enrollment["temporal_split"]["holdout_boundary_ms"]
    for row in frame[["matchId","game_start_timestamp_ms"]].to_dict("records"):
        member=members[row["matchId"]]
        if member["split"]!="holdout" or member["gameStartTimestamp"]<boundary or row["game_start_timestamp_ms"]!=member["gameStartTimestamp"]:
            raise PermissionError("Non-holdout ID or invalid holdout timestamp")


def validate_bundle(fitted, expected, key, enrollment):
    import numpy as np
    if (fitted["model_key"]!=key or fitted["features"]!=expected["features"] or
        fitted["selected_C"]!=expected["selected_C"] or fitted["classifier"].C!=expected["selected_C"] or
        fitted["cohort_key"]!=enrollment["cohort_key"] or
        fitted["fit_membership_sha256"]!=expected["fit_membership_sha256"] or
        fitted["holdout_boundary_ms"]!=enrollment["temporal_split"]["holdout_boundary_ms"] or
        fitted["calibration"] is not None or fitted["decision_threshold"]!=0.5 or
        not fitted["final_refit_performed"] or not np.array_equal(fitted["classifier"].classes_,[0,1])):
        raise ValueError("Frozen refitted inference bundle changed")


def evaluate(frame, enrollment, plan, previous, bundle, output, control):
    import joblib
    import numpy as np
    import pandas as pd
    validate_holdout_frame(frame,enrollment,plan)
    settings=bundle["protocol"]["evaluation"]["bootstrap"]
    predictions,models={},{}
    for key,contract in bundle["contract"]["models"].items():
        horizon=contract["horizon_minutes"]
        names=contract["required_features"]
        if any(contract["features"][n]["available_at_ms"]>horizon*60000 for n in names):
            raise ValueError("Future feature violates horizon")
        rows=frame.loc[frame[f"eligible_{horizon}m"]].sort_values("matchId").copy()
        if len(rows)<bundle["protocol"]["split"]["minimum_eligible_per_horizon"]["holdout"] or rows["win"].nunique()!=2:
            raise ValueError("Insufficient eligible holdout matches or classes")
        if not rows["valid_match"].all() or not rows["win"].isin([0,1]).all():
            raise ValueError("Invalid eligible holdout labels")
        x=rows[names].astype(float)
        if np.isinf(x.to_numpy()).any():
            raise ValueError("Infinite holdout features")
        expected=previous["models"][key]
        fitted=joblib.load(check_binding(expected["artifact"]))
        validate_bundle(fitted,expected,key,enrollment)
        # Exactly one call per frozen horizon, using transform only.
        probability=fitted["classifier"].predict_proba(fitted["preprocessing"].transform(x))[:,1]
        metrics=metric_values(rows["win"].to_numpy(),probability)
        pred=pd.DataFrame(dict(matchId=rows["matchId"].to_numpy(),win=rows["win"].astype(int).to_numpy(),probability=probability))
        path=output/f"holdout-predictions-{horizon}m.parquet"
        pred.to_parquet(path,index=False)
        predictions[key]=pred
        models[key]=dict(horizon_minutes=horizon,eligible_matches=len(rows),features=names,
            selected_C=expected["selected_C"],fit_count=0,predict_proba_calls=1,
            decision_threshold=0.5,calibration=None,artifact=expected["artifact"],
            class_counts={str(int(k)):int(v) for k,v in rows["win"].value_counts().items()},
            metrics=metrics,intervals=stratified_intervals(pred["win"].to_numpy(),probability,settings,control=control),
            predictions=record(path))
    paired=predictions["mid_20m"].merge(predictions["early_10m"],on="matchId",suffixes=("_20","_10"),validate="one_to_one").sort_values("matchId")
    if len(paired)!=len(predictions["mid_20m"]) or not paired["win_20"].equals(paired["win_10"]):
        raise ValueError("Paired horizon cohort or truth differs")
    comparison=dict(scope="secondary: identical holdout IDs eligible at 20 minutes",
        matches=len(paired),early_metrics=metric_values(paired["win_20"],paired["probability_10"]),
        mid_metrics=models["mid_20m"]["metrics"],difference="20m minus 10m on the same IDs",
        differences=stratified_intervals(paired["win_20"].to_numpy(),paired["probability_20"].to_numpy(),settings,
            comparator=paired["probability_10"].to_numpy(),control=control))
    return models,comparison


def v1_integrity():
    baseline=read_json(PROJECT_ROOT/"data/manifests/v2/baseline-inventory.json")
    result=[dict(path=r["path"],passed=sha256_file(PROJECT_ROOT/r["path"])==(r.get("sha256") or r["expected_sha256"]))
        for r in baseline["repository"]["tracked_files"]+baseline["v1"]["artifact_checks"]]
    if not all(r["passed"] for r in result): raise ValueError("Protected v1 evidence changed")
    return result


def run_stage11(predecessor_path,directory,control_path,audit_path):
    import pandas as pd
    import pyarrow.parquet as pq
    output,control=output_path(directory),output_path(control_path)
    guard=PathAudit();guard.install()
    began=time.perf_counter()
    previous,bundle=verify_predecessor(predecessor_path)
    code=code_fingerprints()
    audit_path=output_path(audit_path)/"worker/audit-report.json"
    audit=read_json(audit_path)
    if audit["status"]!="passed" or audit["code_fingerprints"]!=code or not audit["code_unchanged_during_tests"]:
        raise PermissionError("Current release implementation has not passed regression")
    enrollment_path=check_binding(previous["enrollment"])
    enrollment=verify_enrollment(enrollment_path,COHORT_KEY,"run_pipeline",bundle)
    source_index=read_json(check_binding(enrollment["source_index"]))
    indexes=[read_json(check_binding(b)) for b in source_index["shard_indexes"]]
    plan=derive_holdout_plan(enrollment,indexes,source_index["shard_indexes"])
    output.mkdir(parents=True,exist_ok=True)
    plan_path=output/"holdout-plan.json";atomic_json(plan_path,plan)
    plan_binding=record(plan_path)
    integrity=v1_integrity()
    started=create_start_ledger(PROJECT_ROOT/"data/manifests/v2",dict(
        predecessor=record(Path(predecessor_path).resolve()),enrollment=previous["enrollment"],
        event_source=previous["event_source"],holdout_plan=plan_binding,audit=record(audit_path),
        code_transition=record(PROJECT_ROOT/"data/manifests/v2/stage-11-code-transition.json"),
        code_fingerprints=code,protocol_freeze_sha256=bundle["freeze_sha256"],
        inference_manifest=previous["inference_manifest"],models={k:v["artifact"] for k,v in previous["models"].items()},
        output_directory=output.relative_to(PROJECT_ROOT).as_posix(),evaluation=bundle["protocol"]["evaluation"]))
    atomic_json(output/"progress.json",dict(phase="release_started",matches=len(plan["ids"])))
    prepared=prepare_holdout(plan,enrollment,started,plan_binding,previous["enrollment"],output,control,bundle["contract"])
    frame=pd.concat([pq.read_table(check_binding(b)).to_pandas() for b in prepared["feature_parts"]],ignore_index=True)
    atomic_json(output/"progress.json",dict(phase="inference_and_bootstrap",matches=len(frame)))
    models,paired=evaluate(frame,enrollment,plan,previous,bundle,output,control)
    integrity=v1_integrity();load_bundle()
    for m in previous["models"].values(): check_binding(m["artifact"])
    check_active_release(started,plan_binding,previous["enrollment"])
    if guard.violation_count or code_fingerprints()!=code:
        raise RuntimeError("Release I/O audit or code stability check failed")
    result=dict(schema_version=1,stage=11,status="evaluation_completed_pending_supervisor_seal",
        predecessor=record(Path(predecessor_path).resolve()),enrollment=previous["enrollment"],
        event_source=previous["event_source"],release_started=started,holdout_plan=plan_binding,
        models=models,paired_horizon_comparison=paired,preparation=prepared,
        bootstrap=bundle["protocol"]["evaluation"]["bootstrap"],model_fit_count=0,
        v1_integrity=integrity,io_audit=guard.report(),code_fingerprints=code,
        independent_source_verification=enrollment["_source_verification"],
        holdout_v1_payload_decoded=False,holdout_v2_payload_decoded=True,release_count=1,
        post_release_tuning=False,frozen_policy_changed=False,
        population_verification=enrollment["population_verification"],duration_seconds=time.perf_counter()-began)
    atomic_json(output/"stage11-evaluation.json",result)
    atomic_json(output/"progress.json",dict(phase="evaluation_completed_pending_supervisor_seal"))
    print(json.dumps(dict(status=result["status"],eligible={k:m["eligible_matches"] for k,m in models.items()})),flush=True)
    return result


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("predecessor","output","control","audit"):parser.add_argument("--"+name,required=True)
    args=parser.parse_args()
    run_stage11(args.predecessor,args.output,args.control,args.audit)
