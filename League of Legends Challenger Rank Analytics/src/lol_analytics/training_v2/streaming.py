"""Disk-spooled, replayable preparation with an authoritative SQLite checkpoint.

Registered synthetic and separately enrolled development sources are admitted.
No model fitting lives here. Extraction starts after EOF.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import sqlite3
import sys
import time
from typing import Any
import uuid

from .features import INVALID_NUMBER, PROJECTED_COLUMNS, extract_match, integer
from .governance import (
    PROJECT_ROOT, FixtureSource, authorize_source, implementation_bindings, load_bundle, sha256_file,
)

MAX_JSON_LINE_BYTES = 4 * 1024 * 1024
MAX_EVENT_BYTES = 128 * 1024
MAX_BATCH_ROWS = 10_000
MAX_PART_MATCHES = 512


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def atomic_json(path: Path, value: Any) -> None:
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    with temporary.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(canonical_json(value) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def output_path(path: str | Path) -> Path:
    resolved = Path(path).resolve()
    allowed = (PROJECT_ROOT / "artifacts/training-v2").resolve()
    if resolved == allowed or not resolved.is_relative_to(allowed):
        raise PermissionError("Pipeline outputs must stay below artifacts/training-v2")
    return resolved


@contextmanager
def run_lock(directory: Path) -> Iterator[None]:
    stream = (directory / "run.lock").open("a+b")
    if stream.seek(0, os.SEEK_END) == 0:
        stream.write(b"0")
        stream.flush()
    stream.seek(0)
    acquired = False
    try:
        if sys.platform == "win32":
            import msvcrt
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        acquired = True
        yield
    finally:
        if acquired:
            if sys.platform == "win32":
                import msvcrt
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
        stream.close()


def project_row(row: Mapping[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for name in PROJECTED_COLUMNS:
        value = row.get(name)
        if isinstance(value, float) and not math.isfinite(value):
            value = INVALID_NUMBER
        if value is not None and not isinstance(value, (str, bool, int, float)):
            raise ValueError(f"Projected event column must be scalar: {name}")
        result[name] = value
    if len(canonical_json(result).encode("utf-8")) > MAX_EVENT_BYTES:
        raise ValueError("Projected event exceeds the bounded record limit")
    return result


class ProjectedReader:
    """JSONL byte seek; Parquet deterministic row replay with projected batches.

    Parquet replay is O(prefix rows), not instant seek. Reader support does not
    enroll any Parquet source: the public runner still authorizes before opening.
    """

    def __init__(self, source: FixtureSource, cursor: dict[str, int], batch_size: int) -> None:
        self.source, self.cursor, self.batch_size = source, dict(cursor), batch_size
        self.stream: Any = None
        self.parquet: Any = None
        self.iterator: Any = None
        self.eof = False

    def __enter__(self) -> ProjectedReader:
        try:
            if self.source.path.suffix.lower() in (".jsonl", ".ndjson"):
                self.stream = self.source.path.open("rb")
                self.stream.seek(self.cursor.get("byte_offset", 0))
            elif self.source.path.suffix.lower() in (".parquet", ".pq"):
                self._open_parquet()
            else:
                raise ValueError("Only projected JSONL and Parquet readers are implemented")
        except BaseException:
            self.__exit__()
            raise
        return self

    def _open_parquet(self) -> None:
        import pyarrow.parquet as pq
        if self.parquet is not None:
            self.parquet.close()
        self.parquet = pq.ParquetFile(self.source.path, memory_map=False, pre_buffer=False)
        available = self.parquet.schema_arrow.names
        if not {"matchId", "timestamp", "type"}.issubset(available):
            raise ValueError("Missing required source columns")
        columns = [name for name in PROJECTED_COLUMNS if name in available]
        self.iterator = self.parquet.iter_batches(batch_size=self.batch_size, columns=columns, use_threads=False)
        self._skip = self.cursor.get("row", 0)

    def set_batch_size(self, value: int) -> None:
        if value != self.batch_size:
            self.batch_size = value
            if self.parquet is not None:
                self._open_parquet()

    def next_batch(self) -> list[dict[str, Any]]:
        if self.stream is not None:
            rows = []
            while len(rows) < self.batch_size:
                line = self.stream.readline(MAX_JSON_LINE_BYTES + 1)
                if not line:
                    self.eof = True
                    break
                if len(line) > MAX_JSON_LINE_BYTES:
                    raise ValueError("Source JSONL record exceeds the bounded reader limit")
                if line.strip():
                    row = json.loads(line)
                    if not isinstance(row, dict):
                        raise ValueError("Each event must be a JSON object")
                    rows.append(project_row(row))
                    self.cursor["row"] = self.cursor.get("row", 0) + 1
                self.cursor["byte_offset"] = self.stream.tell()
            return rows
        while True:
            try:
                batch = next(self.iterator)
            except StopIteration:
                self.eof = True
                return []
            if self._skip >= batch.num_rows:
                self._skip -= batch.num_rows
                continue
            if self._skip:
                batch = batch.slice(self._skip)
                self._skip = 0
            rows = [project_row(row) for row in batch.to_pylist()]
            self.cursor["row"] = self.cursor.get("row", 0) + len(rows)
            return rows

    def __exit__(self, *args: Any) -> None:
        if self.stream is not None:
            self.stream.close()
        if self.parquet is not None:
            self.parquet.close()


class Spool:
    def __init__(self, path: Path, identity: dict[str, Any], *, resume: bool) -> None:
        if resume and not path.is_file():
            raise ValueError("Resume requires the existing authoritative state.sqlite")
        if not resume and path.exists():
            raise FileExistsError("Refusing to overwrite pipeline state")
        self.db = sqlite3.connect(path, isolation_level=None, timeout=5)
        try:
            if resume:
                stored = self.get("identity")
                if stored != identity:
                    raise ValueError("Resume source/protocol/implementation identity changed")
                if self.db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ValueError("SQLite checkpoint integrity check failed")
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.execute("PRAGMA temp_store=FILE")
            self.db.execute("PRAGMA cache_size=-32768")
            self.db.execute("PRAGMA wal_autocheckpoint=1000")
            for name, expected in (("synchronous", 2), ("temp_store", 1), ("cache_size", -32768)):
                if self.db.execute("PRAGMA " + name).fetchone()[0] != expected:
                    raise RuntimeError("Required SQLite configuration was not installed: " + name)
            if not resume:
                self.db.executescript("""
                    CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT NOT NULL) WITHOUT ROWID;
                    CREATE TABLE matches(
                        match_id TEXT PRIMARY KEY, conflict INTEGER NOT NULL DEFAULT 0,
                        identity_missing INTEGER NOT NULL DEFAULT 0,
                        part_id INTEGER, valid INTEGER, eligible10 INTEGER, eligible20 INTEGER
                    ) WITHOUT ROWID;
                    CREATE INDEX pending_matches ON matches(part_id,match_id);
                    CREATE TABLE events(
                        match_id TEXT NOT NULL,event_key TEXT NOT NULL,payload TEXT NOT NULL,
                        timestamp INTEGER,ordinal INTEGER NOT NULL,
                        PRIMARY KEY(match_id,event_key)
                    ) WITHOUT ROWID;
                    CREATE INDEX ordered_events ON events(match_id,timestamp,ordinal);
                    CREATE TABLE parts(id INTEGER PRIMARY KEY,sha256 TEXT NOT NULL,rows INTEGER NOT NULL);
                    CREATE TABLE quality(horizon TEXT NOT NULL,reason TEXT NOT NULL,count INTEGER NOT NULL,
                        PRIMARY KEY(horizon,reason)) WITHOUT ROWID;
                """)
                with self.transaction():
                    for key, value in {
                        "identity": identity, "phase": "ingest", "cursor": {"row": 0, "byte_offset": 0},
                        "rows_seen": 0, "unique_events": 0, "duplicate_events": 0, "conflicting_events": 0,
                        "sequence": 0, "batch_size": 5000,
                    }.items():
                        self.set(key, value)
        except BaseException:
            self.db.close()
            raise

    @contextmanager
    def transaction(self) -> Iterator[None]:
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            raise

    def get(self, key: str) -> Any:
        row = self.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        if row is None:
            raise ValueError("Missing checkpoint field: " + key)
        return json.loads(row[0])

    def set(self, key: str, value: Any) -> None:
        self.db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (key, canonical_json(value)))

    def add(self, key: str, count: int = 1) -> None:
        self.set(key, self.get(key) + count)

    def ingest(self, rows: list[dict[str, Any]]) -> None:
        counters = {key: self.get(key) for key in (
            "rows_seen", "unique_events", "duplicate_events", "conflicting_events"
        )}
        for row in rows:
            match_id = row.get("matchId")
            if not isinstance(match_id, str) or not match_id.strip() or len(match_id) > 160:
                raise ValueError("Missing or invalid matchId; row cannot be assigned safely")
            payload = canonical_json(project_row(row))
            if len(payload.encode("utf-8")) > MAX_EVENT_BYTES:
                raise ValueError("Projected event exceeds the bounded record limit")
            event_id = row.get("eventId")
            numeric_id = integer(event_id)
            valid_identity = (
                numeric_id is not None and numeric_id >= 0
            ) or (isinstance(event_id, str) and bool(event_id.strip()) and event_id != INVALID_NUMBER and len(event_id) <= 160)
            if not valid_identity:
                event_key = "payload:" + hashlib.sha256(payload.encode()).hexdigest()
            else:
                event_key = "id:" + (str(numeric_id) if numeric_id is not None else str(event_id))
                if len(event_key) > 200:
                    raise ValueError("Invalid oversized eventId")
            self.db.execute("INSERT OR IGNORE INTO matches(match_id) VALUES(?)", (match_id,))
            if not valid_identity:
                self.db.execute("UPDATE matches SET identity_missing=1 WHERE match_id=?", (match_id,))
            previous = self.db.execute("SELECT payload FROM events WHERE match_id=? AND event_key=?", (match_id, event_key)).fetchone()
            if previous is not None:
                if previous[0] == payload:
                    counters["duplicate_events"] += 1
                else:
                    counters["conflicting_events"] += 1
                    self.db.execute("UPDATE matches SET conflict=1 WHERE match_id=?", (match_id,))
            else:
                timestamp = integer(row.get("timestamp"))
                if timestamp is not None and not -9_223_372_036_854_775_808 <= timestamp <= 9_223_372_036_854_775_807:
                    timestamp = None
                self.db.execute("INSERT INTO events VALUES(?,?,?,?,?)", (
                    match_id, event_key, payload, timestamp, counters["rows_seen"],
                ))
                counters["unique_events"] += 1
            counters["rows_seen"] += 1
        for key, value in counters.items():
            self.set(key, value)

    def events(self, match_id: str) -> Iterator[dict[str, Any]]:
        cursor = self.db.execute("SELECT payload FROM events WHERE match_id=? ORDER BY timestamp,ordinal", (match_id,))
        for (payload,) in cursor:
            yield json.loads(payload)

    def counts(self) -> dict[str, int]:
        total, processed, valid, early, mid = self.db.execute("""
            SELECT COUNT(*),COUNT(part_id),COALESCE(SUM(valid),0),
                COALESCE(SUM(eligible10),0),COALESCE(SUM(eligible20),0) FROM matches
        """).fetchone()
        return {
            "rows_seen": self.get("rows_seen"),
            "unique_events": self.get("unique_events"),
            "duplicate_events": self.get("duplicate_events"), "conflicting_events": self.get("conflicting_events"),
            "matches_seen": total, "matches_written": processed, "matches_pending": total - processed,
            "valid_matches": valid, "invalid_matches": processed - valid,
            "eligible_10m": early, "eligible_20m": mid,
            "excluded_10m": processed - early, "excluded_20m": processed - mid,
            "committed_parts": self.db.execute("SELECT COUNT(*) FROM parts").fetchone()[0],
        }

    def checkpoint(self, directory: Path) -> dict[str, Any]:
        counts = self.counts()
        if counts["rows_seen"] != counts["unique_events"] + counts["duplicate_events"] + counts["conflicting_events"]:
            raise ValueError("Input accounting does not reconcile")
        if self.db.execute("SELECT COALESCE(SUM(rows),0) FROM parts").fetchone()[0] != counts["matches_written"]:
            raise ValueError("Committed-part accounting does not reconcile")
        value = {
            "schema_version": 1, "synthetic_only": self.get("identity").get("synthetic_only", True), "identity": self.get("identity"),
            "sequence": self.get("sequence"), "phase": self.get("phase"), "cursor": self.get("cursor"),
            "batch_size": self.get("batch_size"), "counts": counts,
            "authoritative_checkpoint": "state.sqlite (including its SQLite-managed WAL if present)",
            "pending_match_state": "events and matches tables; no in-memory history required",
            "processed_ids": "matches WHERE part_id IS NOT NULL",
            "committed_output_checksums": "parts table (id,sha256,rows)",
            "json_export_may_lag_database_after_crash": True,
            "real_training_performed": False,
        }
        atomic_json(directory / "checkpoint.json", value)
        return value

    def close(self) -> None:
        self.db.close()


def feature_schema(contract: Mapping[str, Any]) -> Any:
    import pyarrow as pa
    fields = [
        pa.field("matchId", pa.string(), nullable=False),
        pa.field("game_start_timestamp_ms", pa.int64()),
        pa.field("gameVersion", pa.string()), pa.field("region", pa.string()),
        pa.field("duration_ms", pa.int64()), pa.field("win", pa.int8()),
        pa.field("valid_match", pa.bool_(), nullable=False),
        pa.field("quality_flags", pa.list_(pa.string()), nullable=False),
    ]
    for minutes in (10, 20):
        fields += [
            pa.field(f"eligible_{minutes}m", pa.bool_(), nullable=False),
            pa.field(f"exclusion_reasons_{minutes}m", pa.list_(pa.string()), nullable=False),
            pa.field(f"snapshot_timestamp_{minutes}_ms", pa.int64()),
            pa.field(f"snapshot_lag_{minutes}_ms", pa.int64()),
        ]
    fields += [pa.field(name, pa.float64()) for name in contract["models"]["mid_20m"]["required_features"]]
    return pa.schema(fields)


def validate_part(path: Path, schema: Any, expected_rows: int) -> None:
    import pyarrow.parquet as pq
    with pq.ParquetFile(path, memory_map=False, pre_buffer=False) as part:
        if not part.schema_arrow.equals(schema, check_metadata=False) or part.metadata.num_rows != expected_rows:
            raise ValueError("Temporary feature part failed schema or row-count validation")
        for batch in part.iter_batches(batch_size=128, use_threads=False):
            for row in batch.to_pylist():
                if row["win"] not in (None, 0, 1):
                    raise ValueError("Invalid target in feature part")
                for key, value in row.items():
                    if "_diff_" in key or key.startswith("first_"):
                        if value is not None and (not math.isfinite(value) or (key.startswith("first_") and value not in (-1, 0, 1))):
                            raise ValueError("Feature violates finite-number/side-indicator contract")
                for minutes in (10, 20):
                    if row[f"eligible_{minutes}m"]:
                        lag = row[f"snapshot_lag_{minutes}_ms"]
                        if not row["valid_match"] or lag is None or not 0 <= lag <= 30_000:
                            raise ValueError("Eligible row has invalid snapshot provenance")
                        if row["duration_ms"] < minutes * 60_000 or row[f"exclusion_reasons_{minutes}m"]:
                            raise ValueError("Eligible row has incompatible duration/exclusion reasons")
                        if row["win"] is None or row[f"gold_diff_{minutes}"] is None:
                            raise ValueError("Eligible row is missing required gold or target")
                    if minutes == 20 and row["eligible_20m"] and not row["eligible_10m"]:
                        raise ValueError("20-minute eligibility requires a valid 10-minute point")


def recover_parts(spool: Spool, directory: Path, schema: Any) -> None:
    for part_id, expected_hash, rows in spool.db.execute("SELECT id,sha256,rows FROM parts ORDER BY id"):
        path = directory / "features" / f"part-{part_id:06d}.parquet"
        if not path.is_file() or path.is_symlink() or sha256_file(path) != expected_hash:
            raise ValueError("Committed output missing or changed; resume aborted")
        validate_part(path, schema, rows)
        assigned = spool.db.execute("SELECT COUNT(*) FROM matches WHERE part_id=?", (part_id,)).fetchone()[0]
        if assigned != rows:
            raise ValueError("Committed output membership count changed")
    for path in (directory / "features").iterdir():
        if path.is_symlink() or not path.is_file():
            raise ValueError("Unexpected link/directory inside feature parts")
        part_id = None
        if path.name.startswith("part-") and path.suffix == ".parquet":
            try:
                part_id = int(path.stem[5:])
            except ValueError:
                pass
        known = part_id is not None and path.name == f"part-{part_id:06d}.parquet" and spool.db.execute("SELECT 1 FROM parts WHERE id=?", (part_id,)).fetchone() is not None
        if not known:
            orphaned = directory / "orphaned"
            orphaned.mkdir(exist_ok=True)
            os.replace(path, orphaned / (path.name + "." + uuid.uuid4().hex))


def commit_part(
    spool: Spool, directory: Path, rows: list[dict[str, Any]], schema: Any,
    fault: Callable[[str], None],
) -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq
    part_id = spool.db.execute("SELECT COALESCE(MAX(id),-1)+1 FROM parts").fetchone()[0]
    final = directory / "features" / f"part-{part_id:06d}.parquet"
    temporary = final.with_suffix(".parquet.tmp")
    if final.exists() or temporary.exists():
        raise FileExistsError("Unrecovered feature output exists")
    table = pa.Table.from_pylist(rows, schema=schema)
    pq.write_table(table, temporary, compression="snappy", row_group_size=128, use_dictionary=False)
    # Explicit file flush before the rename. Sudden power loss may still require
    # filesystem-specific directory durability; missing committed parts fail closed.
    with temporary.open("rb+") as stream:
        os.fsync(stream.fileno())
    fault("part_after_temp_write")
    validate_part(temporary, schema, len(rows))
    digest = sha256_file(temporary)
    os.replace(temporary, final)
    fault("part_after_rename")
    with spool.transaction():
        spool.db.execute("INSERT INTO parts VALUES(?,?,?)", (part_id, digest, len(rows)))
        for row in rows:
            changed = spool.db.execute("""
                UPDATE matches SET part_id=?,valid=?,eligible10=?,eligible20=?
                WHERE match_id=? AND part_id IS NULL
            """, (part_id, row["valid_match"], row["eligible_10m"], row["eligible_20m"], row["matchId"])).rowcount
            if changed != 1:
                raise ValueError("Duplicate or missing output identity")
            for horizon, reasons in (
                ("10m", row["exclusion_reasons_10m"]), ("20m", row["exclusion_reasons_20m"]),
                ("quality", row["quality_flags"]),
                ("missing_feature", [name for name, value in row.items() if ("_diff_" in name or name.startswith("first_")) and value is None and row[f"eligible_{name.rsplit('_', 1)[1]}m"]]),
            ):
                for reason in reasons:
                    spool.db.execute("""
                        INSERT INTO quality VALUES(?,?,1)
                        ON CONFLICT(horizon,reason) DO UPDATE SET count=count+1
                    """, (horizon, reason))
        spool.add("sequence")
        fault("part_before_commit")
    fault("part_after_commit")
    spool.checkpoint(directory)


def _control(path: Path | None) -> str | None:
    if path is None or not path.exists():
        return None
    if path.stat().st_size > 8192:
        raise ValueError("Oversized resource-control file")
    request = json.loads(path.read_text(encoding="utf-8-sig")).get("requested_action")
    if request not in ("reduce_batch", "checkpoint_and_stop"):
        raise ValueError("Unknown resource-control request")
    return request


def run_pipeline(
    source_path: str | Path, directory: str | Path, *, cohort_key: str,
    resume: bool = False, batch_size: int = 5000, part_matches: int = 256,
    control_path: str | Path | None = None, pause_after_batches: int | None = None,
    fault_hook: Callable[[str], None] | None = None,
    source_manifest: str | Path | None = None,
) -> dict[str, Any]:
    bundle = load_bundle()
    source = authorize_source(source_path, cohort_key, bundle, source_manifest=source_manifest)
    if not 1 <= batch_size <= MAX_BATCH_ROWS or not 1 <= part_matches <= MAX_PART_MATCHES:
        raise ValueError("Require batch rows 1..10000 and part matches 1..512")
    if pause_after_batches is not None and pause_after_batches < 1:
        raise ValueError("pause_after_batches must be positive")
    directory = output_path(directory)
    control = output_path(control_path) if control_path is not None else None
    if directory.exists() and not resume:
        raise FileExistsError("Use a fresh run directory or explicitly resume it")
    if resume and not directory.is_dir():
        raise ValueError("Resume directory does not exist")
    directory.mkdir(parents=True, exist_ok=resume)
    for name in ("features", "state.sqlite", "state.sqlite-wal", "state.sqlite-shm", "run.lock", "orphaned"):
        member = directory / name
        if member.is_symlink() or not member.resolve().is_relative_to(directory):
            raise PermissionError("Pipeline state/output links are not accepted")
    (directory / "features").mkdir(exist_ok=True)
    identity = {
        "schema_version": 1, "cohort_key": source.cohort_key,
        "source_path": str(source.path.relative_to(PROJECT_ROOT)), "source_sha256": source.sha256,
        "source_revision": source.revision, "protocol_freeze_sha256": bundle["freeze_sha256"],
        "implementation": implementation_bindings(), "event_coverage_complete": source.coverage_complete,
        "scientific_evidence": False, "synthetic_only": source.synthetic_only,
        "source_manifest_sha256": sha256_file(Path(source_manifest)) if source_manifest is not None else None,
    }
    fault = fault_hook or (lambda point: None)
    timings = dict(read_seconds=0.0, state_seconds=0.0, extraction_seconds=0.0, write_seconds=0.0)
    with run_lock(directory):
        spool = Spool(directory / "state.sqlite", identity, resume=resume)
        try:
            schema = feature_schema(bundle["contract"]).with_metadata({b"v2_identity_sha256": hashlib.sha256(canonical_json(identity).encode()).hexdigest().encode()})
            recover_parts(spool, directory, schema)
            spool.checkpoint(directory)  # regenerate an absent/stale JSON export from SQLite
            request = _control(control)
            active_batch = min(batch_size, spool.get("batch_size")) if resume else batch_size
            if request == "reduce_batch":
                active_batch = max(1, active_batch // 2)
            reduced = request == "reduce_batch"
            status = "completed"
            batches_done = 0
            if request != "checkpoint_and_stop" and spool.get("phase") == "ingest":
                with ProjectedReader(source, spool.get("cursor"), active_batch) as reader:
                    while True:
                        request = _control(control)
                        if request == "checkpoint_and_stop":
                            status = "checkpointed_stop"
                            break
                        if request == "reduce_batch" and not reduced:
                            active_batch = max(1, active_batch // 2)
                            reader.set_batch_size(active_batch)
                            reduced = True
                        phase_started = time.perf_counter()
                        rows = reader.next_batch()
                        timings["read_seconds"] += time.perf_counter() - phase_started
                        phase_started = time.perf_counter()
                        with spool.transaction():
                            spool.ingest(rows)
                            spool.set("cursor", reader.cursor)
                            spool.set("batch_size", active_batch)
                            if reader.eof:
                                if sha256_file(source.path) != source.sha256:
                                    raise ValueError("Source changed during ingestion; no extraction admitted")
                                spool.set("phase", "extract")
                            spool.add("sequence")
                            fault("ingest_before_commit")
                        fault("ingest_after_commit")
                        spool.checkpoint(directory)
                        timings["state_seconds"] += time.perf_counter() - phase_started
                        batches_done += 1
                        if pause_after_batches is not None and batches_done >= pause_after_batches:
                            status = "checkpointed_stop"
                            break
                        if reader.eof:
                            break
            if request == "checkpoint_and_stop":
                status = "checkpointed_stop"
            if status == "completed" and spool.get("phase") == "extract":
                while True:
                    request = _control(control)
                    if request == "checkpoint_and_stop":
                        status = "checkpointed_stop"
                        break
                    chunk_size = max(1, part_matches // 2) if request == "reduce_batch" else part_matches
                    pending = spool.db.execute("SELECT match_id,conflict,identity_missing FROM matches WHERE part_id IS NULL ORDER BY match_id LIMIT ?", (chunk_size,)).fetchall()
                    if not pending:
                        with spool.transaction():
                            spool.set("phase", "complete")
                            spool.add("sequence")
                        fault("complete_after_commit")
                        break
                    phase_started = time.perf_counter()
                    rows = [extract_match(
                        match_id, spool.events(match_id), bundle["contract"],
                        coverage_complete=source.coverage_complete,
                        input_issues=(
                            (["conflicting_duplicate_event"] if conflict else [])
                            + (["missing_or_invalid_event_identity"] if identity_missing else [])
                        ),
                    ) for match_id, conflict, identity_missing in pending]
                    timings["extraction_seconds"] += time.perf_counter() - phase_started
                    phase_started = time.perf_counter()
                    commit_part(spool, directory, rows, schema, fault)
                    timings["write_seconds"] += time.perf_counter() - phase_started
            checkpoint = spool.checkpoint(directory)
            quality = [dict(zip(("horizon", "reason", "count"), row)) for row in spool.db.execute("SELECT horizon,reason,count FROM quality ORDER BY horizon,reason")]
            report = {
                "schema_version": 1, "status": status, "phase": spool.get("phase"),
                "synthetic_only": source.synthetic_only, "real_training_performed": False, "raw_v1_holdout_opened": False,
                "counts": checkpoint["counts"], "quality_reason_counts": quality,
                "checkpoint": "checkpoint.json", "state_and_part_catalog": "state.sqlite",
                "features": "features/part-*.parquet (only catalogued committed parts are consumable)",
                "source_revision": source.revision, "identity": identity,
                "resume_supported": True, "new_source_enrollment_supported": True,
                "resource_measurements": "See enclosing Windows supervisor resource-samples.jsonl; this report is not RAM profiling",
                "phase_timings_seconds": timings,
            }
            atomic_json(directory / "quality-report.json", report)
            return report
        finally:
            spool.close()
