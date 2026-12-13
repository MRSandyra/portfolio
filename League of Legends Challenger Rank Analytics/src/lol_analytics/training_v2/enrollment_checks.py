"""Recompute admission from pinned identity evidence instead of manifest claims."""
from __future__ import annotations

from collections import Counter, defaultdict
import datetime

from .governance import project_path


def source_layout(indexes: list[dict]):
    counts = Counter()
    locations = defaultdict(list)
    groups = {}
    for shard_number, shard in enumerate(indexes):
        seen = set()
        for group in shard["row_groups"]:
            number = group["row_group"]
            if number in seen or not isinstance(number, int) or number < 0:
                raise ValueError("Duplicate or invalid indexed row group")
            seen.add(number)
            if any(not isinstance(identity, str) or not identity or not isinstance(n, int) or isinstance(n, bool) or n <= 0 for identity, n in group["identities"].items()):
                raise ValueError("Invalid source identity accounting")
            key = shard_number, number
            groups[key] = set(group["identities"])
            counts.update(group["identities"])
            for identity in groups[key]:
                locations[identity].append(key)
    return counts, locations, groups


def derive_plans(members: list[dict], indexes: list[dict], bindings: list[dict], *, profile_train=350, profile_validation=100):
    counts, locations, groups = source_layout(indexes)
    train = {r["matchId"] for r in members if r["split"] == "train"}
    validation = {r["matchId"] for r in members if r["split"] == "validation"}
    development = train | validation
    safe = {identity for identity in development if identity in locations and all(groups[key] <= development for key in locations[identity])}
    ordered_train = [r["matchId"] for r in members if r["matchId"] in train & safe]
    ordered_validation = [r["matchId"] for r in members if r["matchId"] in validation & safe]
    if len(ordered_train) < profile_train or len(ordered_validation) < profile_validation:
        raise ValueError("Insufficient complete development-only coverage for profiling")

    def plan(targets):
        planned = []
        for number, shard in enumerate(indexes):
            wanted = [g["row_group"] for g in shard["row_groups"] if set(g["identities"]) & targets]
            if wanted:
                if any(not groups[(number, group)] <= development for group in wanted):
                    raise PermissionError("Plan would decode protected payloads")
                planned.append({"shard_index": bindings[number], "row_groups": wanted})
        return {"ids": sorted(targets), "expected_rows": {identity: counts[identity] for identity in sorted(targets)}, "plan": planned, "holdout_labels_authorized": False}

    selected = set(ordered_train[:profile_train] + ordered_validation[:profile_validation])
    profile = dict(plan(selected), train_count=profile_train, validation_count=profile_validation, baseline_C=1.0)
    stage9 = dict(plan(safe), train_count=len(train & safe), validation_count=len(validation & safe), boundary_excluded_ids=sorted(development - safe), boundary_exclusion_reason="Complete payload coverage cannot be decoded without also decoding an unregistered or holdout identity in a shared Parquet row group")
    return profile, stage9


def verify_membership(data, metadata, source_counts, excluded, protocol):
    from .enrollment import temporal_memberships
    by_id = {r["matchId"]: r for r in metadata}
    if len(by_id) != len(metadata):
        raise ValueError("Duplicate authoritative companion identity")
    rows = [by_id[identity] for identity in (set(source_counts) & by_id.keys()) - excluded]
    expected_members, expected_split = temporal_memberships(rows, protocol)
    if data["members"] != expected_members or data["temporal_split"] != expected_split:
        raise ValueError("Enrollment differs from authoritative source identities or metadata")
    if data["excluded_v1_asia_ids"] != sorted(excluded):
        raise PermissionError("V1 exclusion list differs from registered diagnostic evidence")
    return expected_members


def verify_registered_content(data: dict, bundle: dict) -> dict:
    import pandas as pd
    import pyarrow.parquet as pq
    from .enrollment import METADATA_COLUMNS, check_binding, read_json
    from .source_index import record

    index = read_json(check_binding(data["source_index"]))
    if index["status"] != "metadata_index_complete" or index["event_source"] != data["event_source"] or index["protocol_freeze_sha256"] != bundle["freeze_sha256"]:
        raise ValueError("Enrollment source index identity changed")
    excluded_path = project_path("artifacts/shift-validation-2000/cross_region_predictions_10m.csv")
    required_bindings = [data["source_index"], index["companion"], index["hub_metadata"], index["source_tree"], record(excluded_path)] + index["shard_indexes"]
    supplied = {binding["path"]: binding["sha256"] for binding in data["evidence_bindings"]}
    if any(supplied.get(binding["path"]) != binding["sha256"] for binding in required_bindings):
        raise ValueError("Enrollment omits required source or exclusion evidence")
    companion = next(x for x in bundle["admission"]["candidate_sources"] if x["role"] == "metadata_index_candidate_only")
    if index["companion_source"] != {"dataset": companion["dataset"], "revision": companion["revision"]}:
        raise PermissionError("Unregistered companion source")
    frozen_metadata = read_json(project_path("data/manifests/v2/source-metadata-evidence.json"))
    expected = next(x for x in frozen_metadata["companion_metadata"]["metadata_files"] if x["path"] == "matches/region_asia-00000.parquet")
    if index["companion"]["sha256"] != expected["lfs_sha256"]:
        raise ValueError("Companion is not the frozen metadata object")
    metadata_path = check_binding(index["companion"])
    with pq.ParquetFile(metadata_path) as parquet:
        columns = [c for c in parquet.schema_arrow.names if c in METADATA_COLUMNS]
        metadata = parquet.read(columns=columns, use_threads=False).to_pylist()
    starts = {row["matchId"]: row["gameStartTimestamp"] for row in metadata}
    hub = read_json(check_binding(index["hub_metadata"]))
    tree = read_json(check_binding(index["source_tree"]))
    source = data["event_source"]
    if hub["sha"] != source["revision"] or source["upstream_split"] != "train_region_asia":
        raise PermissionError("Source revision or metadata/split mapping is not admitted")
    prefix = "events/" + source["upstream_split"] + "-"
    expected_paths = {r["rfilename"] for r in hub["siblings"] if r["rfilename"].startswith(prefix)}
    tree_by_path = {r["path"]: r for r in tree}
    indexes = [read_json(check_binding(binding)) for binding in index["shard_indexes"]]
    if not expected_paths or {r["source_path"] for r in indexes} != expected_paths or len(indexes) != len(expected_paths):
        raise ValueError("Source index does not cover every pinned upstream shard")
    total_rows = 0
    total_bytes = 0
    for shard in indexes:
        upstream = tree_by_path[shard["source_path"]]
        if shard["cache"]["sha256"] != upstream["lfs"]["oid"] or shard["bytes"] != upstream["size"]:
            raise ValueError("Cached shard differs from pinned source tree")
        cache = check_binding(shard["cache"])
        with pq.ParquetFile(cache, pre_buffer=False, memory_map=False) as parquet:
            if parquet.schema_arrow.names != shard["columns"] or parquet.metadata.num_rows != shard["rows"] or parquet.num_row_groups != len(shard["row_groups"]):
                raise ValueError("Source index schema or row count changed")
            for number, indexed in enumerate(shard["row_groups"]):
                # Identity decoding is authorized for indexing; no labels/payloads.
                identity_metadata = parquet.read_row_group(number, columns=["matchId", "gameStartTimestamp"], use_threads=False)
                identities = identity_metadata["matchId"].to_pylist()
                timestamps = identity_metadata["gameStartTimestamp"].to_pylist()
                if any(identity in starts and starts[identity] != timestamp for identity, timestamp in zip(identities, timestamps)):
                    raise ValueError("Source timestamp differs from pinned companion metadata")
                actual = Counter(identities)
                if indexed["row_group"] != number or indexed["identities"] != dict(actual) or indexed["rows"] != sum(actual.values()):
                    raise ValueError("Source identity index differs from the actual pinned shard")
            total_rows += parquet.metadata.num_rows
            total_bytes += upstream["size"]
    if total_bytes != index["compressed_cache_bytes"]:
        raise ValueError("Source cache byte accounting changed")
    excluded_rows = pd.read_csv(excluded_path, usecols=["matchId"])["matchId"]
    excluded = set(excluded_rows)
    asia = read_json(project_path("data/manifests/asia-train-105.json"))
    if len(excluded_rows) != len(excluded) or len(excluded) != asia["matches"] or asia["horizon_coverage"]["10m"]["eligible_matches"] != asia["matches"]:
        raise ValueError("Diagnostic identity evidence is incomplete")
    counts, _, _ = source_layout(indexes)
    members = verify_membership(data, metadata, counts, excluded, bundle["protocol"])
    if any(r["region"] != "asia" or r["matchId"].split("_", 1)[0] not in {"KR", "JP1"} for r in members):
        raise PermissionError("Candidate identity namespace differs from registered population")
    for name in ["americas-2000.json", "americas-test-105.json", "europe-test-300.json"]:
        other = read_json(project_path("data/manifests/" + name))
        if {"KR", "JP1"} & set(other["platform_distribution"]):
            raise PermissionError("V1 platform namespace separation failed")
    holdout = read_json(project_path("data/manifests/europe-future-500.json"))["holdout"]
    boundary = int(datetime.datetime.fromisoformat(holdout["time_range_utc"]["start"]).timestamp() * 1000)
    if any(r["gameStartTimestamp"] >= boundary for r in members):
        raise PermissionError("V1 holdout time separation failed")
    profile, stage9 = derive_plans(members, indexes, index["shard_indexes"])
    if data["profile"] != profile or ("stage9_development" in data and data["stage9_development"] != stage9):
        raise ValueError("Frozen source plan, coverage or profile baseline differs from recomputed metadata")
    missing = [c for c in ("queueId", "mapId", "gameMode") if c not in columns]
    if data["population_verification"]["missing_columns"] != missing:
        raise ValueError("Population verification claim differs from source schema")
    return {"source_shards_verified": len(indexes), "identity_rows_verified": total_rows, "identity_metadata_columns_verified": ["matchId", "gameStartTimestamp"], "outcome_columns_decoded": False}
