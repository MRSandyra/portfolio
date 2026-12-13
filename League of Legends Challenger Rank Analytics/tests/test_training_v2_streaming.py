"""Transactional integration checks on registered or generated synthetic fixtures."""

from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import uuid

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from lol_analytics.training_v2 import streaming
from lol_analytics.training_v2.features import extract_match
from lol_analytics.training_v2.governance import FIXTURE_KEY, PROJECT_ROOT, FixtureSource, load_bundle, sha256_file
from lol_analytics.training_v2.streaming import ProjectedReader, Spool, atomic_json, project_row, run_lock, run_pipeline


SOURCE = PROJECT_ROOT / "data/sample/events.jsonl"


@pytest.fixture
def run_dir():
    # Preserve test artifacts; no recursive removal of user directories.
    return PROJECT_ROOT / "artifacts/training-v2" / ("pipeline-tests-" + uuid.uuid4().hex)


def run(directory, **kwargs):
    return run_pipeline(SOURCE, directory, cohort_key=FIXTURE_KEY, **kwargs)


def output_rows(directory):
    with sqlite3.connect(directory / "state.sqlite") as db:
        part_ids = [row[0] for row in db.execute("SELECT id FROM parts ORDER BY id")]
    rows = []
    for part_id in part_ids:
        with pq.ParquetFile(directory / "features" / f"part-{part_id:06d}.parquet") as part:
            rows.extend(part.read(use_threads=False).to_pylist())
    return sorted(rows, key=lambda row: row["matchId"])


def minimal_event(match_id, timestamp, event_id, kind="CHAMPION_KILL"):
    return {"matchId": match_id, "eventId": event_id, "timestamp": timestamp, "type": kind,
            "gameStartTimestamp": 1_742_000_000_000, "gameVersion": "15.7.1", "region": "fixture"}


def test_registered_fixture_matches_small_reference_and_accounting(run_dir):
    result = run(run_dir, batch_size=3, part_matches=2)
    assert result["status"] == "completed" and result["phase"] == "complete"
    assert result["synthetic_only"] and not result["real_training_performed"]
    grouped = {}
    for line in SOURCE.read_text().splitlines():
        event = json.loads(line)
        grouped.setdefault(event["matchId"], []).append(event)
    contract = load_bundle()["contract"]
    expected = sorted([
        extract_match(match_id, iter(events), contract, coverage_complete=True)
        for match_id, events in grouped.items()
    ], key=lambda row: row["matchId"])
    assert output_rows(run_dir) == expected
    counts = result["counts"]
    assert counts["matches_written"] == len(grouped) == counts["matches_seen"]
    assert counts["matches_pending"] == 0
    assert counts["valid_matches"] + counts["invalid_matches"] == counts["matches_written"]
    for horizon in (10, 20):
        assert counts[f"eligible_{horizon}m"] + counts[f"excluded_{horizon}m"] == len(grouped)
    assert counts["rows_seen"] == counts["unique_events"] + counts["duplicate_events"] + counts["conflicting_events"]


def test_pause_resume_reproduces_all_features_without_duplicates(run_dir):
    first = run(run_dir, batch_size=1, part_matches=2, pause_after_batches=5)
    assert first["status"] == "checkpointed_stop" and first["counts"]["matches_written"] == 0
    (run_dir / "checkpoint.json").write_text('{"stale":true}')
    result = run(run_dir, resume=True, batch_size=7, part_matches=3)
    reference_dir = run_dir.with_name(run_dir.name + "-reference")
    run(reference_dir, batch_size=10_000, part_matches=12)
    assert output_rows(run_dir) == output_rows(reference_dir)
    assert result["counts"]["matches_pending"] == 0
    assert len({row["matchId"] for row in output_rows(run_dir)}) == result["counts"]["matches_written"]


@pytest.mark.parametrize("point", [
    "ingest_before_commit", "ingest_after_commit", "part_after_temp_write",
    "part_after_rename", "part_before_commit", "part_after_commit", "complete_after_commit",
])
def test_crash_boundaries_recover_exactly_once(run_dir, point):
    fired = False

    def fault(name):
        nonlocal fired
        if not fired and name == point:
            fired = True
            raise RuntimeError("synthetic injected failure")

    with pytest.raises(RuntimeError, match="synthetic injected failure"):
        run(run_dir, batch_size=5, part_matches=2, fault_hook=fault)
    assert fired
    result = run(run_dir, resume=True, batch_size=2, part_matches=2)
    reference_dir = run_dir.with_name(run_dir.name + "-reference")
    run(reference_dir, batch_size=1000, part_matches=12)
    assert output_rows(run_dir) == output_rows(reference_dir)
    assert result["phase"] == "complete" and result["counts"]["matches_pending"] == 0
    if point in ("part_after_temp_write", "part_after_rename", "part_before_commit"):
        assert any((run_dir / "orphaned").iterdir())


@pytest.mark.parametrize("point", [
    "ingest_before_commit", "ingest_after_commit", "part_after_temp_write",
    "part_after_rename", "part_before_commit", "part_after_commit", "complete_after_commit",
])
def test_abrupt_process_exit_recovers_wal_and_outputs_exactly_once(run_dir, point):
    child_code = """
import os, sys
from lol_analytics.training_v2.governance import FIXTURE_KEY, PROJECT_ROOT
from lol_analytics.training_v2.streaming import run_pipeline
def crash(name):
    if name == sys.argv[2]:
        os._exit(71)
run_pipeline(PROJECT_ROOT / 'data/sample/events.jsonl', sys.argv[1],
             cohort_key=FIXTURE_KEY, batch_size=5, part_matches=2, fault_hook=crash)
raise RuntimeError('Expected crash point was not reached')
"""
    child = subprocess.run(
        [sys.executable, "-c", child_code, str(run_dir), point],
        cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=30,
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
    )
    assert child.returncode == 71, child.stdout + child.stderr
    resumed = run(run_dir, resume=True, batch_size=3, part_matches=2)
    reference_dir = run_dir.with_name(run_dir.name + "-reference")
    run(reference_dir, batch_size=1000, part_matches=12)
    assert resumed["phase"] == "complete" and resumed["counts"]["matches_pending"] == 0
    assert output_rows(run_dir) == output_rows(reference_dir)


def test_committed_feature_corruption_is_rejected(run_dir):
    run(run_dir, batch_size=5, part_matches=2)
    part = run_dir / "features/part-000000.parquet"
    with part.open("r+b") as stream:
        stream.write(b"FAIL")
    with pytest.raises(ValueError, match="Committed output missing or changed"):
        run(run_dir, resume=True)


def test_changed_implementation_identity_is_rejected_on_resume(run_dir):
    run(run_dir, batch_size=1, pause_after_batches=1)
    with sqlite3.connect(run_dir / "state.sqlite") as db:
        stored = json.loads(db.execute("SELECT value FROM meta WHERE key='identity'").fetchone()[0])
        stored["source_revision"] = "different-revision"
        db.execute("UPDATE meta SET value=? WHERE key='identity'", (json.dumps(stored),))
    with pytest.raises(ValueError, match="identity changed"):
        run(run_dir, resume=True)


@pytest.mark.parametrize("key", ["future_europe_500", "diagnostic_asia_105", "not-enrolled"])
def test_forbidden_source_rejected_before_any_source_loader(run_dir, monkeypatch, key):
    def forbidden_loader(*args, **kwargs):
        raise AssertionError("Source reader must never be constructed")
    monkeypatch.setattr(streaming, "ProjectedReader", forbidden_loader)
    with pytest.raises(PermissionError):
        run_pipeline(PROJECT_ROOT / "data/raw/do-not-open.parquet", run_dir, cohort_key=key)
    assert not run_dir.exists()


def test_fixture_key_cannot_authorize_an_arbitrary_path(run_dir, monkeypatch):
    monkeypatch.setattr(streaming, "ProjectedReader", lambda *args: pytest.fail("loader called"))
    with pytest.raises(PermissionError):
        run_pipeline(PROJECT_ROOT / "data/raw/do-not-open.parquet", run_dir, cohort_key=FIXTURE_KEY)
    assert not run_dir.exists()


def test_interleaved_matches_late_rows_and_deduplication_stay_on_disk(tmp_path):
    spool = Spool(tmp_path / "fixture.sqlite", {"fixture": True}, resume=False)
    try:
        a = minimal_event("a", 100, 1)
        b_end = minimal_event("b", 200, 2, "GAME_END")
        with spool.transaction():
            spool.ingest([project_row(a), project_row(b_end)])
        with spool.transaction():
            spool.ingest([project_row(a), project_row(minimal_event("b", 50, 1)),
                          project_row(minimal_event("unfinished", 10, 1))])
        conflict = deepcopy(a)
        conflict["timestamp"] = 99
        with spool.transaction():
            spool.ingest([project_row(conflict)])
        assert [row["timestamp"] for row in spool.events("b")] == [50, 200]
        counts = spool.counts()
        assert counts["matches_seen"] == counts["matches_pending"] == 3
        assert counts["duplicate_events"] == counts["conflicting_events"] == 1
        assert counts["rows_seen"] == 6 and counts["unique_events"] == 4
        assert spool.db.execute("SELECT conflict FROM matches WHERE match_id='a'").fetchone()[0] == 1
    finally:
        spool.close()


def test_missing_event_identity_is_flagged_instead_of_assumed_unique(tmp_path):
    spool = Spool(tmp_path / "fixture.sqlite", {"fixture": True}, resume=False)
    try:
        with spool.transaction():
            spool.ingest([project_row(minimal_event("missing-id", 100, None))])
        assert spool.db.execute("SELECT identity_missing FROM matches").fetchone()[0] == 1
    finally:
        spool.close()


def test_projected_parquet_reader_replays_rows_and_bounds_batches(tmp_path):
    path = tmp_path / "synthetic.parquet"
    rows = [dict(minimal_event("synthetic", i, i), unselected_large_field="ignored") for i in range(11)]
    pq.write_table(pa.Table.from_pylist(rows), path, row_group_size=4)
    # Low-level generated fixture, not a new source enrolled into the public runner.
    source = FixtureSource(path, sha256_file(path), "generated-test", "generated-low-level-test")
    with ProjectedReader(source, {"row": 3}, 2) as reader:
        result = []
        while not reader.eof:
            batch = reader.next_batch()
            assert len(batch) <= 2
            assert all("unselected_large_field" not in row for row in batch)
            result.extend(batch)
    assert [row["eventId"] for row in result] == list(range(3, 11))


def test_reduce_signal_is_applied_once_and_control_stop_is_resumable(run_dir):
    run_dir.parent.mkdir(parents=True, exist_ok=True)
    control = run_dir.with_suffix(".control.json")
    atomic_json(control, {"requested_action": "reduce_batch"})
    run(run_dir, batch_size=8, control_path=control)
    checkpoint = json.loads((run_dir / "checkpoint.json").read_text())
    assert checkpoint["batch_size"] == 4
    next_dir = run_dir.with_name(run_dir.name + "-stop")
    atomic_json(control, {"requested_action": "checkpoint_and_stop"})
    result = run(next_dir, control_path=control)
    assert result["status"] == "checkpointed_stop" and result["counts"]["rows_seen"] == 0
    resumed = run(next_dir, resume=True)  # no stale control file supplied
    assert resumed["status"] == "completed" and resumed["phase"] == "complete"


def test_existing_output_and_concurrent_run_are_rejected(run_dir):
    run_dir.mkdir(parents=True)
    with pytest.raises(FileExistsError):
        run(run_dir)
    with run_lock(run_dir):
        with pytest.raises((OSError, BlockingIOError)):
            with run_lock(run_dir):
                pytest.fail("Concurrent lock unexpectedly acquired")


def test_source_change_at_eof_prevents_feature_extraction(run_dir, monkeypatch):
    monkeypatch.setattr(streaming, "sha256_file", lambda path: "not-the-frozen-source-hash")
    with pytest.raises(ValueError, match="Source changed during ingestion"):
        run(run_dir, batch_size=10_000)
    assert not list((run_dir / "features").iterdir())


def test_oversized_selected_field_rejected_before_batch_accumulation():
    row = minimal_event("bounded", 1, 1)
    row["region"] = "x" * streaming.MAX_EVENT_BYTES
    with pytest.raises(ValueError, match="bounded record limit"):
        project_row(row)


def test_parquet_quality_catalog_preserves_null_and_reconciles_invalid_matches(tmp_path):
    source_rows = [json.loads(line) for line in SOURCE.read_text().splitlines()]
    match_id = source_rows[0]["matchId"]
    valid_rows = [deepcopy(row) for row in source_rows if row["matchId"] == match_id]
    for row in valid_rows:
        if row["timestamp"] == 600_000 and row["type"] == "STATE_SNAPSHOT":
            row["xp_1"] = None
    incomplete_rows = [dict(deepcopy(row), matchId="synthetic-incomplete") for row in valid_rows if row["type"] != "GAME_END"]
    spool = Spool(tmp_path / "fixture.sqlite", {"synthetic": True}, resume=False)
    (tmp_path / "features").mkdir()
    try:
        with spool.transaction():
            spool.ingest([project_row(row) for row in valid_rows + incomplete_rows])
            spool.set("phase", "extract")
        contract = load_bundle()["contract"]
        rows = [extract_match(key, spool.events(key), contract, coverage_complete=True)
                for key in (match_id, "synthetic-incomplete")]
        assert rows[0]["eligible_10m"] and rows[0]["xp_diff_10"] is None
        assert not rows[1]["valid_match"] and rows[1]["win"] is None
        streaming.commit_part(spool, tmp_path, rows, streaming.feature_schema(contract), lambda point: None)
        counts = spool.counts()
        assert counts["matches_written"] == 2 and counts["matches_pending"] == 0
        assert counts["valid_matches"] == counts["invalid_matches"] == 1
        assert counts["eligible_10m"] == counts["excluded_10m"] == 1
        assert counts["eligible_20m"] == counts["excluded_20m"] == 1
        missing = spool.db.execute("SELECT count FROM quality WHERE horizon='missing_feature' AND reason='xp_diff_10'").fetchone()
        assert missing == (1,)
        with pq.ParquetFile(tmp_path / "features/part-000000.parquet") as part:
            restored = part.read(use_threads=False).to_pylist()
        assert restored[0]["xp_diff_10"] is None
        assert not restored[1]["eligible_10m"] and restored[1]["win"] is None
    finally:
        spool.close()
