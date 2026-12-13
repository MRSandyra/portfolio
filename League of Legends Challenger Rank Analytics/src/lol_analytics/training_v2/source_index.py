"""Revision-bound source cache and identity-only index; never decode event payloads."""
from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import time
import urllib.request
import uuid

from .governance import PROJECT_ROOT, load_bundle, project_path, sha256_file
from .streaming import atomic_json, output_path


def record(path: Path) -> dict:
    return {"path": path.relative_to(PROJECT_ROOT).as_posix(), "sha256": sha256_file(path)}


def fetch_json(url: str) -> dict | list:
    with urllib.request.urlopen(url, timeout=30) as response:
        payload = response.read(8_000_001)
    if len(payload) > 8_000_000:
        raise ValueError("Oversized source metadata")
    return json.loads(payload)


def download(url: str, target: Path, size: int, digest: str) -> None:
    allowed = (PROJECT_ROOT / "artifacts/training-v2").resolve()
    if target.is_symlink() or not target.resolve().is_relative_to(allowed):
        raise PermissionError("Source cache links or paths outside v2 artifacts are refused before I/O")
    if not isinstance(size, int) or isinstance(size, bool) or size <= 0 or len(digest) != 64:
        raise ValueError("Invalid pinned download size or checksum")
    if target.exists():
        if target.stat().st_size != size or sha256_file(target) != digest:
            raise ValueError("Cached source checksum changed: " + target.name)
        return
    temporary = target.with_name(target.name + "." + uuid.uuid4().hex + ".tmp")
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=45) as response, temporary.open("wb") as stream:
                remaining = size
                while remaining:
                    block = response.read(min(256_000, remaining))
                    if not block:
                        raise ValueError("Truncated source download")
                    stream.write(block)
                    remaining -= len(block)
                if response.read(1):
                    raise ValueError("Source exceeds registered size")
            if sha256_file(temporary) != digest:
                raise ValueError("Downloaded source checksum differs from pinned Hub metadata")
            temporary.replace(target)
            return
        except Exception:
            if attempt == 2:
                raise
            time.sleep(attempt + 1)


def index_source(directory: str | Path) -> dict:
    import pyarrow.parquet as pq

    bundle = load_bundle()
    output = output_path(directory)
    output.mkdir(parents=True, exist_ok=True)
    cache = output / "source-cache"
    if cache.is_symlink() or not cache.resolve().is_relative_to(output):
        raise PermissionError("Source cache directory must remain inside this index output")
    cache.mkdir(exist_ok=True)
    candidates = bundle["admission"]["candidate_sources"]
    source = next(x for x in candidates if x["role"] == "historical_expansion_candidate_only")
    companion = next(x for x in candidates if x["role"] == "metadata_index_candidate_only")
    split = "train_region_asia"
    if split not in source["candidate_splits"] or split in bundle["admission"]["prohibited_bulk_source_splits"]:
        raise PermissionError("Source split is not a metadata-index candidate")
    started = time.perf_counter()
    hub = fetch_json(f"https://huggingface.co/api/datasets/{source['dataset']}/revision/{source['revision']}")
    if hub["sha"] != source["revision"]:
        raise ValueError("Event source revision changed")
    atomic_json(output / "event-hub-metadata.json", hub)
    tree = fetch_json(f"https://huggingface.co/api/datasets/{source['dataset']}/tree/{source['revision']}/events?recursive=false&expand=false&limit=1000")
    atomic_json(output / "event-tree.json", tree)
    shards = sorted((x for x in tree if x["path"].startswith(f"events/{split}-") and x["path"].endswith(".parquet")), key=lambda x: x["path"])
    expected_names = {x["rfilename"] for x in hub["siblings"] if x["rfilename"].startswith(f"events/{split}-")}
    if not shards or {x["path"] for x in shards} != expected_names:
        raise ValueError("Incomplete pinned event split listing")
    metadata_evidence = json.loads(project_path("data/manifests/v2/source-metadata-evidence.json").read_text(encoding="utf-8-sig"))
    meta = next(x for x in metadata_evidence["companion_metadata"]["metadata_files"] if x["path"] == "matches/region_asia-00000.parquet")
    meta_path = output / "companion-asia.parquet"
    download(f"https://huggingface.co/datasets/{companion['dataset']}/resolve/{companion['revision']}/{meta['path']}", meta_path, meta["bytes"], meta["lfs_sha256"])

    def one(shard: dict) -> dict:
        path = cache / Path(shard["path"]).name
        download(f"https://huggingface.co/datasets/{source['dataset']}/resolve/{source['revision']}/{shard['path']}", path, shard["size"], shard["lfs"]["oid"])
        groups = []
        with pq.ParquetFile(path, pre_buffer=False, memory_map=False) as parquet:
            if not {"matchId", "eventId", "timestamp", "type", "gameStartTimestamp"}.issubset(parquet.schema_arrow.names):
                raise ValueError("Missing event contract columns")
            for group in range(parquet.num_row_groups):
                # Decode identities only. Full compressed objects are cached and hashed;
                # payload/label column chunks are not decoded during this operation.
                values = parquet.read_row_group(group, columns=["matchId"], use_threads=False).column(0).to_pylist()
                if any(not isinstance(value, str) or not value for value in values):
                    raise ValueError("Missing source identity")
                groups.append({"row_group": group, "rows": len(values), "identities": dict(Counter(values))})
            result = {"source_path": shard["path"], "cache": {"path": path.relative_to(PROJECT_ROOT).as_posix(), "sha256": shard["lfs"]["oid"]}, "bytes": shard["size"], "rows": parquet.metadata.num_rows, "columns": parquet.schema_arrow.names, "row_groups": groups}
        target = output / (path.stem + "-identities.json")
        atomic_json(target, result)
        return record(target)

    indexed = []
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(one, shard) for shard in shards]
        for future in as_completed(futures):
            indexed.append(future.result())
            print(json.dumps({"phase": "identity_index", "completed_shards": len(indexed), "total_shards": len(shards)}), flush=True)
    result = {"schema_version": 1, "status": "metadata_index_complete", "event_source": {"dataset": source["dataset"], "revision": source["revision"], "upstream_split": split}, "companion_source": {"dataset": companion["dataset"], "revision": companion["revision"]}, "protocol_freeze_sha256": bundle["freeze_sha256"], "companion": record(meta_path), "hub_metadata": record(output / "event-hub-metadata.json"), "source_tree": record(output / "event-tree.json"), "shard_indexes": sorted(indexed, key=lambda x: x["path"]), "compressed_cache_bytes": sum(x["size"] for x in shards), "duration_seconds": time.perf_counter() - started, "decoded_event_columns": ["matchId"], "outcomes_decoded": False, "raw_v1_holdout_opened": False, "cache_note": "Complete compressed Asia train objects are cached; payload decoding requires a later enrolled development-only row-group plan."}
    atomic_json(output / "source-index.json", result)
    print(json.dumps({"status": result["status"], "shards": len(indexed), "bytes": result["compressed_cache_bytes"], "duration_seconds": result["duration_seconds"]}), flush=True)
    return result


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    index_source(parser.parse_args().output)
