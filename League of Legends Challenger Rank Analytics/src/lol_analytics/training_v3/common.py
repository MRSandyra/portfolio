"""Isolated Americas augmentation experiment; frozen v1/v2 remain unchanged."""
from __future__ import annotations
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import time
import urllib.request
import uuid
from lol_analytics.training_v2.auditing import PathAudit,normalized_path
from lol_analytics.training_v2.governance import PROJECT_ROOT,sha256_file
from lol_analytics.training_v2.enrollment import read_json
from lol_analytics.training_v2.source_index import record
from lol_analytics.training_v2.streaming import atomic_json,canonical_json

DATASET="gptilt/lol-ultimate-events-challenger-10m"
REVISION="b7f92499d7efd7990e40c992d305e099c12e8374"
COMPANION="gptilt/lol-basic-matches-challenger-10k"
COMPANION_REVISION="af4114853dee536a25dc731b6e7ec1336db13196"

def output_path(value):
    p=Path(value).resolve()
    if not p.is_relative_to(PROJECT_ROOT/"artifacts/training-v3") or p==PROJECT_ROOT/"artifacts/training-v3":
        raise PermissionError("V3 output must stay under artifacts/training-v3")
    return p

def binding(item):
    p=(PROJECT_ROOT/item["path"]).resolve()
    if not p.is_relative_to(PROJECT_ROOT):raise PermissionError("External evidence path")
    if sha256_file(p)!=item["sha256"]:raise ValueError("Evidence changed: "+item["path"])
    return p

def fingerprints():
    from lol_analytics.training_v2.integrity import code_fingerprints
    result=code_fingerprints()
    paths=list((PROJECT_ROOT/"src/lol_analytics/training_v3").glob("*.py"))
    paths+=list((PROJECT_ROOT/"tests").glob("test_training_v3*"))
    paths+=list((PROJECT_ROOT/"scripts").glob("*training_v3*"))
    for p in paths:result[p.relative_to(PROJECT_ROOT).as_posix()]=sha256_file(p)
    return result

def download(url,target,size,digest):
    target=output_path(target)
    if target.exists():
        if target.stat().st_size!=size or sha256_file(target)!=digest:raise ValueError("Cached source changed")
        return
    temp=target.with_suffix(target.suffix+"."+uuid.uuid4().hex+".partial")
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url,timeout=60) as response,temp.open("wb") as out:
                remaining=size
                while remaining:
                    chunk=response.read(min(262144,remaining))
                    if not chunk:raise ValueError("Truncated pinned source")
                    out.write(chunk);remaining-=len(chunk)
                if response.read(1):raise ValueError("Pinned source too large")
            if sha256_file(temp)!=digest:raise ValueError("Pinned source hash mismatch")
            temp.replace(target);return
        except Exception:
            if attempt==2:raise
            time.sleep(attempt+1)

class Audit(PathAudit):
    """Permit exact identity-only legacy reads inside a scoped metadata reader."""
    def __init__(self):
        super().__init__();self.identity_path=None;self.legacy_identity_reads=[]
    def check_read(self,value,operation="read"):
        if self.identity_path and normalized_path(value)==self.identity_path:
            self.read_checks+=1;return
        super().check_read(value,operation)
    @contextmanager
    def legacy_identity_scope(self,path):
        if self.identity_path:raise PermissionError("Nested legacy metadata scopes forbidden")
        self.identity_path=normalized_path(path)
        try:yield
        finally:self.identity_path=None

    @contextmanager
    def development_scope(self,path):
        expected=(PROJECT_ROOT/"data/raw/events_americas_2000.parquet").resolve()
        if Path(path).resolve()!=expected or self.identity_path:
            raise PermissionError("Only original Americas development payload is reusable")
        self.identity_path=normalized_path(expected)
        try:yield
        finally:self.identity_path=None


def legacy_ids(manifest,guard,columns=("matchId","gameStartTimestamp")):
    import pyarrow.parquet as pq
    if tuple(columns)!=("matchId","gameStartTimestamp"):
        raise PermissionError("Legacy reader permits identity/time columns only")
    d=read_json(PROJECT_ROOT/manifest)
    if "holdout" in d:d=d["holdout"]
    info=d["file"];p=(PROJECT_ROOT/info["path"]).resolve()
    canonical={
        "data/manifests/americas-2000.json":"data/raw/events_americas_2000.parquet",
        "data/manifests/americas-test-105.json":"data/raw/events_americas_test_105.parquet",
        "data/manifests/europe-future-500.json":"data/raw/events_europe_future_500.parquet",
        "data/manifests/europe-test-300.json":"data/raw/events_europe_test_300.parquet",
        "data/manifests/asia-train-105.json":"data/raw/events_asia_train_105.parquet"}
    if canonical.get(manifest)!=info["path"] or p.is_symlink():
        raise PermissionError("Legacy identity source is not canonical")
    values={}
    with guard.legacy_identity_scope(p):
        if sha256_file(p)!=info["sha256"]:raise ValueError("Legacy raw hash mismatch")
        with pq.ParquetFile(p,pre_buffer=False,memory_map=False) as file:
            for batch in file.iter_batches(columns=list(columns),batch_size=5000,use_threads=False):
                for row in batch.to_pylist():
                    identity,start=row["matchId"],row["gameStartTimestamp"]
                    if identity in values and values[identity]!=start:raise ValueError("Legacy timestamp conflict")
                    values[identity]=start
    if len(values)!=d["matches"]:raise ValueError("Legacy identity count differs")
    guard.legacy_identity_reads.append(dict(manifest=manifest,raw=info,columns=list(columns),matches=len(values),outcomes_decoded=False))
    return values

def progress(root,phase,**details):
    value=dict(phase=phase,**details);atomic_json(root/"progress.json",value)
    print(json.dumps(value),flush=True)

def protected_snapshot():
    review=read_json(PROJECT_ROOT/"data/manifests/v2/stages-1-12-audit.json")
    baseline=read_json(PROJECT_ROOT/"data/manifests/v2/baseline-inventory.json")
    records=baseline["repository"]["tracked_files"]+baseline["v1"]["artifact_checks"]
    result={}
    for r in records:
        expected=r.get("sha256") or r["expected_sha256"]
        if r["path"]=="README.md":expected=review["readme"]["sha256"]
        p=PROJECT_ROOT/r["path"]
        if sha256_file(p)!=expected:raise ValueError("Pre-upgrade protected evidence changed")
        result[r["path"]]=expected
    for p in (PROJECT_ROOT/"data/manifests/v2").glob("*.json"):
        result[p.relative_to(PROJECT_ROOT).as_posix()]=sha256_file(p)
    from lol_analytics.training_v2.integrity import code_fingerprints
    if code_fingerprints()!=review["current_code_fingerprints"]:raise ValueError("Frozen v2 code changed")
    return result

def check_snapshot(snapshot):
    for path,digest in snapshot.items():
        if sha256_file(PROJECT_ROOT/path)!=digest:raise ValueError("Protected evidence changed: "+path)


def load_protocol():
    p=PROJECT_ROOT/"data/manifests/v3/experiment-protocol.json"
    if sha256_file(p)!=p.with_suffix(".sha256").read_text(encoding="ascii").strip():raise ValueError("Frozen v3 protocol changed")
    d=read_json(p);binding(d["feature_contract"]);binding(d["source_index"]);binding(d["bootstrap"])
    return d

def ensure_unreleased(base=None):
    folder=Path(base) if base else PROJECT_ROOT/"data/manifests/v3"
    if any((folder/n).exists() for n in ("release-started.json","release-completed.json","final-results-v3.json")):
        raise PermissionError("V3 release has started; real training and retry are locked")
