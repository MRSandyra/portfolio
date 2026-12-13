"""Bounded shared feature preparation for original and additional Americas."""
from collections import Counter
import sqlite3
import uuid
from .common import *
from lol_analytics.training_v2.features import PROJECTED_COLUMNS,integer,INVALID_NUMBER,extract_match
from lol_analytics.training_v2.streaming import Spool,project_row,feature_schema,commit_part,_control

class CompactSpool(Spool):
    """Same identity/conflict semantics, storing only non-null projected fields."""
    def ingest(self,rows):
        counters={k:self.get(k) for k in ("rows_seen","unique_events","duplicate_events","conflicting_events")}
        for row in rows:
            r=project_row(row);identity=r["matchId"]
            if not isinstance(identity,str) or not identity.strip() or len(identity)>160:raise ValueError("Invalid match ID")
            payload=canonical_json({k:v for k,v in r.items() if v is not None})
            event_id=r.get("eventId");numeric=integer(event_id)
            valid=(numeric is not None and numeric>=0) or (isinstance(event_id,str) and bool(event_id.strip()) and event_id!=INVALID_NUMBER and len(event_id)<=160)
            key=("id:"+(str(numeric) if numeric is not None else str(event_id))) if valid else "payload:"+hashlib.sha256(payload.encode()).hexdigest()
            self.db.execute("INSERT OR IGNORE INTO matches(match_id) VALUES(?)",(identity,))
            if not valid:self.db.execute("UPDATE matches SET identity_missing=1 WHERE match_id=?",(identity,))
            prior=self.db.execute("SELECT payload FROM events WHERE match_id=? AND event_key=?",(identity,key)).fetchone()
            if prior is not None:
                if prior[0]==payload:counters["duplicate_events"]+=1
                else:
                    counters["conflicting_events"]+=1
                    self.db.execute("UPDATE matches SET conflict=1 WHERE match_id=?",(identity,))
            else:
                timestamp=integer(r.get("timestamp"))
                if timestamp is not None and not -9223372036854775808<=timestamp<=9223372036854775807:timestamp=None
                self.db.execute("INSERT INTO events VALUES(?,?,?,?,?)",(identity,key,payload,timestamp,counters["rows_seen"]))
                counters["unique_events"]+=1
            counters["rows_seen"]+=1
        for k,v in counters.items():self.set(k,v)

def canonical_extract(identity,events_factory,contract,issues=()):
    """GAME_END defines duration; later administrative events cannot alter features."""
    ends=[integer(r.get("timestamp")) for r in events_factory() if r.get("type")=="GAME_END"]
    end=ends[0] if len(ends)==1 and ends[0] is not None else None
    ignored=[0]
    def rows():
        for row in events_factory():
            ts=integer(row.get("timestamp"))
            if end is not None and ts is not None and ts>end:
                ignored[0]+=1;continue
            yield row
    result=extract_match(identity,rows(),contract,coverage_complete=True,input_issues=issues)
    return result,ignored[0]

def check_group(actual,indexed,allowed):
    if dict(actual)!=indexed or not set(actual)<=set(allowed):
        raise PermissionError("Protected/unregistered payload group or changed identity coverage")

def prepare_features(root,*,evaluation=False,control=None,release_check=None):
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    root=output_path(root);protocol=load_protocol();plan=protocol["membership"]
    if not evaluation:ensure_unreleased()
    elif release_check is None:raise PermissionError("Evaluation extraction needs an active release ledger")
    guard=Audit();guard.install()
    boot=read_json(root/"bootstrap.json");check_snapshot(boot["protected_snapshot"])
    scope=plan["evaluation"] if evaluation else plan["additional"]
    expected_starts=plan["evaluation_timestamps"] if evaluation else dict(plan["original_timestamps"],**plan["additional_timestamps"])
    targets=set(scope["ids"])
    original=set(plan["original_ids"]) if not evaluation else set()
    directory=root/(("evaluation" if evaluation else "development")+"-"+uuid.uuid4().hex)
    directory.mkdir();(directory/"features").mkdir()
    control=Path(control) if control else None
    contract=read_json(binding(protocol["feature_contract"]))
    code=fingerprints()
    spool=CompactSpool(directory/"state.sqlite",dict(synthetic_only=False,protocol_sha256=sha256_file(PROJECT_ROOT/"data/manifests/v3/experiment-protocol.json"),scope="evaluation" if evaluation else "development"),resume=False)
    counts=Counter();metadata={};issues={};groups=0;legacy_rows=0
    def ingest(table):
        nonlocal groups
        ids=table["matchId"].to_pylist();timestamps=table["gameStartTimestamp"].to_pylist()
        if any(i not in expected_starts or expected_starts[i]!=t for i,t in zip(ids,timestamps)):
            raise PermissionError("Source timestamp or enrolled identity changed")
        counts.update(ids)
        values=table.to_pylist()
        for row in values:
            identity=row["matchId"];state=metadata.setdefault(identity,{})
            for field in ("gameVersion","region","winningTeam","queueId","mapId","gameMode"):
                value=row.get(field)
                if value is None:continue
                if field in state and state[field]!=value:issues.setdefault(identity,set()).add("source_inconsistent_"+field)
                state[field]=value
        with spool.transaction():spool.ingest(values)
        if spool.get("rows_seen")//100000!=(spool.get("rows_seen")-len(values))//100000:
            progress(root,"evaluation_ingest" if evaluation else "development_ingest",events=spool.get("rows_seen"),matches=len(counts))
        if _control(control)=="checkpoint_and_stop":
            spool.checkpoint(directory);raise RuntimeError("Supervisor stopped feature preparation")
    try:
        if not evaluation:
            raw=read_json(PROJECT_ROOT/"data/manifests/americas-2000.json")
            source=PROJECT_ROOT/raw["file"]["path"]
            with guard.development_scope(source):
                if sha256_file(source)!=raw["file"]["sha256"]:raise ValueError("Original development bytes changed")
                with pq.ParquetFile(source,pre_buffer=False,memory_map=False) as f:
                    columns=[c for c in PROJECTED_COLUMNS if c in f.schema_arrow.names]
                    for batch in f.iter_batches(columns=columns,batch_size=5000,use_threads=False):
                        table=pa.Table.from_batches([batch])
                        if not set(table["matchId"].to_pylist())<=original:raise PermissionError("Original source added identities")
                        ingest(table);legacy_rows+=batch.num_rows
                if sha256_file(source)!=raw["file"]["sha256"]:raise ValueError("Original source changed during extraction")
            if legacy_rows!=raw["rows"] or set(counts)!=original:raise ValueError("Not all original 2000 matches retained")
        target_array=pa.array(sorted(targets))
        allowed=set(plan["original_ids"])|targets|set(plan["additional_coverage_excluded_ids"]) if not evaluation else set(plan["evaluation"]["ids"])|set(plan["evaluation_coverage_excluded_ids"])
        for request in scope["plan"]:
            if release_check:release_check()
            shard=read_json(binding(request["shard_index"]));cache=binding(shard["cache"])
            indexed={g["row_group"]:g for g in shard["row_groups"]}
            with pq.ParquetFile(cache,pre_buffer=False,memory_map=False) as f:
                columns=[c for c in PROJECTED_COLUMNS if c in f.schema_arrow.names]
                for number in request["row_groups"]:
                    if release_check:release_check()
                    actual=Counter(f.read_row_group(number,columns=["matchId"],use_threads=False).column(0).to_pylist())
                    check_group(actual,indexed[number]["identities"],allowed)
                    for batch in f.iter_batches(row_groups=[number],columns=columns,batch_size=2500 if _control(control)=="reduce_batch" else 5000,use_threads=False):
                        table=pa.Table.from_batches([batch])
                        table=table.filter(pc.is_in(table["matchId"],value_set=target_array))
                        if table.num_rows:ingest(table)
                    groups+=1
            binding(shard["cache"])
        if any(counts[i]!=n for i,n in scope["expected_rows"].items()):raise ValueError("Additional/evaluation source coverage incomplete")
        expected=original|targets
        if set(counts)!=expected:raise ValueError("Prepared membership changed")
        schema=feature_schema(contract);ignored=0
        while True:
            if _control(control)=="checkpoint_and_stop":raise RuntimeError("Supervisor stopped feature extraction")
            pending=spool.db.execute("SELECT match_id,conflict,identity_missing FROM matches WHERE part_id IS NULL ORDER BY match_id LIMIT 128").fetchall()
            if not pending:break
            rows=[]
            for identity,conflict,missing in pending:
                flags=list(issues.get(identity,()))
                if conflict:flags.append("conflicting_duplicate_event")
                if missing:flags.append("missing_or_invalid_event_identity")
                result,post=canonical_extract(identity,lambda:spool.events(identity),contract,flags)
                rows.append(result);ignored+=post
            commit_part(spool,directory,rows,schema,lambda _:None)
            progress(root,"evaluation_features" if evaluation else "development_features",matches=spool.counts()["matches_written"],total=len(expected))
        with spool.transaction():spool.set("phase","complete")
        spool.checkpoint(directory)
        parts=[record(directory/"features"/f"part-{number:06d}.parquet") for (number,) in spool.db.execute("SELECT id FROM parts ORDER BY id")]
        quality=dict(counts=spool.counts(),reasons=[dict(zip(("horizon","reason","count"),r)) for r in spool.db.execute("SELECT horizon,reason,count FROM quality ORDER BY horizon,reason")])
        if quality["counts"]["matches_written"]!=len(expected) or quality["counts"]["matches_pending"]:raise ValueError("Feature accounting incomplete")
        if guard.violation_count or fingerprints()!=code:raise RuntimeError("I/O audit or source-code stability failed")
        check_snapshot(boot["protected_snapshot"])
        result=dict(schema_version=1,status="complete",scope="evaluation" if evaluation else "development",
            directory=directory.relative_to(PROJECT_ROOT).as_posix(),feature_parts=parts,quality=quality,
            selected_event_rows=sum(counts.values()),legacy_event_rows=legacy_rows,source_rows_by_id=dict(counts),
            source_groups_decoded=groups,postgame_rows_ignored=ignored,io_audit=guard.report(),code_fingerprints=code)
        atomic_json(root/("evaluation-features.json" if evaluation else "development.json"),result)
        return result
    finally:spool.close()

def load_features(descriptor):
    import pandas as pd
    import pyarrow.parquet as pq
    return pd.concat([pq.read_table(binding(b)).to_pandas() for b in descriptor["feature_parts"]],ignore_index=True)
