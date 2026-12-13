"""Pinned compressed downloads and outcome-free source identity indexing."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor,as_completed
from .common import *

SPLITS=("train_region_americas","test_region_europe")

def index_sources(root,control=None):
    import pyarrow.parquet as pq
    root=output_path(root);boot=read_json(root/"bootstrap.json")
    guard=Audit();guard.install();check_snapshot(boot["protected_snapshot"])
    hub=read_json(binding(boot["source_hub"]));tree=read_json(binding(boot["source_tree"]))
    if hub["sha"]!=REVISION:raise ValueError("Pinned source revision changed")
    directory=root/"source";directory.mkdir(exist_ok=True)
    cache=directory/"cache";cache.mkdir(exist_ok=True)
    shards=sorted([s for s in tree if any(s["path"].startswith("events/"+split+"-") for split in SPLITS)],key=lambda s:s["path"])
    expected={r["rfilename"] for r in hub["siblings"] if any(r["rfilename"].startswith("events/"+split+"-") for split in SPLITS)}
    if {s["path"] for s in shards}!=expected:raise ValueError("Incomplete pinned split inventory")
    def one(s):
        p=cache/Path(s["path"]).name
        download(f"https://huggingface.co/datasets/{DATASET}/resolve/{REVISION}/{s['path']}",p,s["size"],s["lfs"]["oid"])
        target=directory/(p.stem+"-identities.json")
        if target.exists():
            d=read_json(target)
            if d["cache"]!=record(p):raise ValueError("Existing identity index changed")
            return record(target)
        groups=[];starts={}
        with pq.ParquetFile(p,pre_buffer=False,memory_map=False) as f:
            for number in range(f.num_row_groups):
                rows=f.read_row_group(number,columns=["matchId","gameStartTimestamp"],use_threads=False).to_pylist()
                counts=Counter()
                for r in rows:
                    i,t=r["matchId"],r["gameStartTimestamp"]
                    if not isinstance(i,str) or not i or not isinstance(t,int) or not 10**12<=t<10**13:
                        raise ValueError("Invalid source identity/time")
                    if i in starts and starts[i]!=t:raise ValueError("Source timestamp conflict")
                    starts[i]=t;counts[i]+=1
                groups.append(dict(row_group=number,rows=len(rows),identities=dict(counts)))
            d=dict(source_path=s["path"],split=next(split for split in SPLITS if p.name.startswith(split+"-")),
                cache=record(p),bytes=s["size"],rows=f.metadata.num_rows,columns=f.schema_arrow.names,
                row_groups=groups,timestamps=starts,decoded_columns=["matchId","gameStartTimestamp"])
        atomic_json(target,d);return record(target)
    results=[]
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures=[pool.submit(one,s) for s in shards]
        for future in as_completed(futures):
            results.append(future.result())
            progress(root,"source_identity_index",complete_shards=len(results),total_shards=len(shards))
    check_snapshot(boot["protected_snapshot"])
    if guard.violation_count:raise PermissionError("Index audit failed")
    result=dict(schema_version=1,status="complete",dataset=DATASET,revision=REVISION,
        splits=list(SPLITS),shard_indexes=sorted(results,key=lambda b:b["path"]),
        compressed_bytes=sum(s["size"] for s in shards),outcome_columns_decoded=False,
        io_audit=guard.report(),bootstrap=record(root/"bootstrap.json"))
    atomic_json(root/"source-index.json",result)
    return result

def derive_plans(boot,shards,bindings):
    original=set(boot["original_americas_ids"]);protected=set(boot["protected_ids"])
    old_starts=boot["original_americas_timestamps"]
    by_split={split:{} for split in SPLITS};locations={split:{} for split in SPLITS};groups={}
    expected={split:Counter() for split in SPLITS}
    for n,s in enumerate(shards):
        split=s["split"]
        for identity,t in s["timestamps"].items():
            if identity in by_split[split] and by_split[split][identity]!=t:raise ValueError("Cross-shard timestamp conflict")
            by_split[split][identity]=t
        for g in s["row_groups"]:
            key=n,g["row_group"];ids=set(g["identities"]);groups[key]=ids
            expected[split].update(g["identities"])
            for identity in ids:locations[split].setdefault(identity,[]).append(key)
    americans=by_split["train_region_americas"]
    if any(i.split("_",1)[0] not in {"NA1","BR1","LA1","LA2"} for i in americans):
        raise PermissionError("Non-Americas platform in training split")
    if any(americans[i]!=t for i,t in old_starts.items() if i in americans):
        raise ValueError("Old source timestamp differs from original v1")
    additional=set(americans)-original-protected
    permitted=original|additional
    safe={i for i in additional if all(groups[k]<=permitted for k in locations["train_region_americas"][i])}
    maximum=max(list(old_starts.values())+[americans[i] for i in safe])
    europe=by_split["test_region_europe"]
    candidates={i for i,t in europe.items() if t>maximum and i not in protected and i not in permitted}
    evaluation={i for i in candidates if all(groups[k]<=candidates for k in locations["test_region_europe"][i])}
    if len(original)!=2000 or original&protected or not safe:
        raise PermissionError("Original or additional training cohort is invalid")
    if len(evaluation)<200:raise ValueError("Insufficient untouched future Europe coverage before release")
    def plan(split,targets,allowed):
        values=[]
        for n,s in enumerate(shards):
            if s["split"]!=split:continue
            wanted=[g["row_group"] for g in s["row_groups"] if set(g["identities"])&targets]
            if wanted:
                if any(not groups[n,g]<=allowed for g in wanted):raise PermissionError("Protected group in payload plan")
                values.append(dict(shard_index=bindings[n],row_groups=wanted))
        return dict(ids=sorted(targets),expected_rows={i:expected[split][i] for i in sorted(targets)},plan=values)
    return dict(original_ids=sorted(original),original_timestamps=old_starts,
        additional=plan("train_region_americas",safe,permitted),
        evaluation=plan("test_region_europe",evaluation,candidates),
        additional_timestamps={i:americans[i] for i in sorted(safe)},
        evaluation_timestamps={i:europe[i] for i in sorted(evaluation)},
        training_max_start_ms=maximum,
        additional_coverage_excluded_ids=sorted(additional-safe),
        evaluation_coverage_excluded_ids=sorted(candidates-evaluation),
        source_identity_counts={s:len(v) for s,v in by_split.items()},
        eval_earliest_ms=min(europe[i] for i in evaluation),
        protected_ids=sorted(protected))

def enroll(root):
    root=output_path(root);boot=read_json(root/"bootstrap.json")
    index=read_json(root/"source-index.json")
    shards=[read_json(binding(b)) for b in index["shard_indexes"]]
    plans=derive_plans(boot,shards,index["shard_indexes"])
    ordered=sorted(plans["original_ids"],key=lambda i:(plans["original_timestamps"][i],i))
    boundaries=[plans["original_timestamps"][ordered[2000*p//100]] for p in (55,70,85)]
    folds=[]
    for n,start in enumerate(boundaries):
        end=boundaries[n+1] if n+1<len(boundaries) else plans["training_max_start_ms"]+1
        validation=[i for i in ordered if start<=plans["original_timestamps"][i]<end]
        train=[i for i in ordered if plans["original_timestamps"][i]<start]
        extra=[i for i,t in plans["additional_timestamps"].items() if t<start]
        if len(validation)<100 or len(train)<500:raise ValueError("Temporal fold too small")
        folds.append(dict(index=n,train_original_ids=train,train_additional_ids=sorted(extra),
            validation_ids=validation,validation_start_ms=start,validation_end_ms=end))
    protocol=dict(schema_version=1,experiment="v3_americas_old_plus_additional",
        user_authorization="Combine original 2000 Americas development with new Americas from the same dataset; fair common evaluation; 12 GB",
        status="frozen_before_event_payloads",dataset=DATASET,revision=REVISION,
        legacy_source=record(PROJECT_ROOT/"data/manifests/americas-2000.json"),
        source_index=record(root/"source-index.json"),bootstrap=record(root/"bootstrap.json"),
        membership=plans,selection_folds=folds,
        primary="10-minute paired ROC-AUC difference augmented minus baseline",
        improvement_rule="Claim established early ranking improvement only if paired 95% bootstrap lower bound exceeds 0; completion is independent of metric direction",
        candidate_C=[0.001,0.01,0.1,1.0,10.0],
        selection="Minimum pooled log loss on identical original-ID chronological validation folds; tie Brier, ROC-AUC, smaller C",
        feature_contract=record(PROJECT_ROOT/"data/contracts/model-input-v2.json"),
        extraction="Same v2 cutoff/null/ownership/snapshot rules for both arms; canonical end-of-match truncation before extraction, with postgame rows accounted separately",
        legacy_complete_cohort_reused=True,old_raw_training_payload_reuse_allowed_only_in_v3=True,
        protected_legacy_access="Identity/time columns and byte checksums only; no protected label/payload decoding",
        final_fit="Baseline eligible original only; augmented eligible original plus additional; selected parameters refit before future Europe evaluation",
        evaluation="Identical unseen future-Europe test IDs for both frozen arms, no fit/tuning/reuse after started ledger",
        bootstrap_settings=dict(iterations=2000,confidence=0.95,random_state=42,method="paired stratified prediction bootstrap",parallel=False),
        threshold=0.5,calibration=None,total_budget_bytes=12000000000,worker_budget_bytes=11000000000,supervisor_reserve_bytes=1000000000,
        known_limits=["Exact queue/map/mode absent where unavailable; source selected via Challenger players",
            "One future-Europe transfer setting; not proof of generalization to all regions or patches",
            "Prediction bootstrap conditional on fitted models; no player-cluster or refit uncertainty"])
    target=PROJECT_ROOT/"data/manifests/v3/experiment-protocol.json"
    target.parent.mkdir(exist_ok=True)
    if target.exists():raise FileExistsError("V3 protocol already frozen")
    atomic_json(target,protocol);target.with_suffix(".sha256").write_text(sha256_file(target)+"\n",encoding="ascii")
    progress(root,"protocol_frozen",original=2000,additional=len(plans["additional"]["ids"]),future_europe=len(plans["evaluation"]["ids"]))
    return protocol
