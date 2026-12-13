"""Metadata-only feasibility for old Americas plus additional Americas."""
from .common import *

def bootstrap(root):
    import pyarrow.parquet as pq
    root=output_path(root);root.mkdir(parents=True,exist_ok=True)
    snapshot=protected_snapshot()
    guard=Audit();guard.install()
    evidence=read_json(PROJECT_ROOT/"data/manifests/v2/source-metadata-evidence.json")
    en=read_json(PROJECT_ROOT/"data/manifests/v2/enrollments/historical-asia-v2.json")
    old_index=read_json(binding(en["source_index"]))
    hub=binding(old_index["hub_metadata"]);tree=binding(old_index["source_tree"])
    roles={}
    for name in ("americas-2000","americas-test-105","europe-future-500","europe-test-300","asia-train-105"):
        roles[name]=legacy_ids("data/manifests/"+name+".json",guard)
    metadata={}
    cache=root/"metadata";cache.mkdir(exist_ok=True)
    for region in ("americas","europe","asia"):
        meta=next(x for x in evidence["companion_metadata"]["metadata_files"] if x["path"]=="matches/region_"+region+"-00000.parquet")
        p=cache/(region+".parquet")
        download(f"https://huggingface.co/datasets/{COMPANION}/resolve/{COMPANION_REVISION}/{meta['path']}",p,meta["bytes"],meta["lfs_sha256"])
        with pq.ParquetFile(p) as f:
            cols=[c for c in ("matchId","gameStartTimestamp","gameDuration","gameVersion","region","platformId","queueId","mapId","gameMode") if c in f.schema_arrow.names]
            metadata[region]=f.read(columns=cols,use_threads=False).to_pylist()
        if len({r["matchId"] for r in metadata[region]})!=len(metadata[region]):raise ValueError("Duplicate companion identity")
    legacy=set(roles["americas-2000"])
    protected=set().union(*(set(x) for k,x in roles.items() if k!="americas-2000"))
    protected.update(m["matchId"] for m in en["members"])
    if legacy & protected:raise PermissionError("Legacy development overlaps protected role")
    by_id={r["matchId"]:r for r in metadata["americas"]}
    missing_legacy=sorted(legacy-by_id.keys())
    if any(by_id[i]["gameStartTimestamp"]!=ts for i,ts in roles["americas-2000"].items() if i in by_id):raise ValueError("Old training metadata differs")
    additional=set(by_id)-legacy-protected
    maximum=max(max(roles["americas-2000"].values()),max(r["gameStartTimestamp"] for r in metadata["americas"]))
    future=[r for r in metadata["europe"] if r["gameStartTimestamp"]>maximum and r["matchId"] not in protected]
    summary=dict(schema_version=1,status="metadata_feasibility_complete",dataset=DATASET,revision=REVISION,
        original_americas_ids=sorted(legacy),original_americas_timestamps=roles["americas-2000"],legacy_missing_from_companion=missing_legacy,additional_americas_metadata_ids=sorted(additional),
        protected_ids=sorted(protected),legacy_identity_reads=guard.legacy_identity_reads,
        original_americas_matches=len(legacy),additional_americas_metadata_candidates=len(additional),
        unused_future_europe_metadata_candidates=len(future),maximum_americas_start_ms=maximum,
        future_europe_metadata_ids=sorted(r["matchId"] for r in future),
        metadata={region:record(cache/(region+".parquet")) for region in metadata},
        source_hub=old_index["hub_metadata"],source_tree=old_index["source_tree"],
        protected_snapshot=snapshot,v2_holdout_payload_decoded=False,
        legacy_outcomes_decoded=False,io_audit=guard.report())
    check_snapshot(snapshot)
    atomic_json(root/"bootstrap.json",summary)
    progress(root,"bootstrap_complete",original=len(legacy),additional_candidates=len(additional),future_europe_candidates=len(future))
