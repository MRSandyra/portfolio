"""Bounded per-match extraction, separate from every frozen v1 feature function."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
import math
from typing import Any


STAT_PREFIXES = ("totalGold", "xp", "minionsKilled", "jungleMinionsKilled", "level")
INVALID_NUMBER = "__invalid_non_finite_numeric__"
STAT_COLUMNS = tuple(f"{prefix}_{slot}" for prefix in STAT_PREFIXES for slot in range(1, 11))
BASE_COLUMNS = (
    "matchId", "eventId", "gameStartTimestamp", "timestamp", "type", "winningTeam",
    "killerTeamId", "killerId", "victimId", "teamId", "monsterType", "buildingType",
    "gameVersion", "region", "queueId", "mapId", "gameMode",
)
PROJECTED_COLUMNS = BASE_COLUMNS + STAT_COLUMNS
KINDS = ("kill", "tower", "dragon", "herald", "baron")
MONSTERS = {"DRAGON": "dragon", "RIFTHERALD": "herald", "BARON_NASHOR": "baron"}


def number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        result = float(value)
    except OverflowError:
        return None
    return result if math.isfinite(result) else None


def integer(value: Any) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    result = number(value)
    return int(result) if result is not None and result.is_integer() else None


def _participant_team(value: Any) -> int | None:
    participant = integer(value)
    if participant is not None and 1 <= participant <= 10:
        return 100 if participant <= 5 else 200
    return None


def event_owner(row: Mapping[str, Any]) -> int | None:
    """Reconcile all applicable signals; contradictory ownership remains unknown."""
    signals: set[int] = set()
    for field in ("killerTeamId",):
        value = row.get(field)
        if value is not None:
            if integer(value) not in (100, 200):
                return None
            signals.add(int(value))
    killer = _participant_team(row.get("killerId"))
    if killer is not None:
        signals.add(killer)
    if row.get("type") == "CHAMPION_KILL":
        victim = _participant_team(row.get("victimId"))
        if victim is not None:
            signals.add(300 - victim)
    if row.get("type") == "BUILDING_KILL" and row.get("teamId") is not None:
        destroyed = integer(row["teamId"])
        if destroyed not in (100, 200):
            return None
        signals.add(300 - destroyed)
    return next(iter(signals)) if len(signals) == 1 else None


class _Window:
    def __init__(self, minutes: int) -> None:
        self.cutoff = minutes * 60_000
        self.snapshot: dict[str, Any] | None = None
        self.snapshot_time: int | None = None
        self.snapshot_conflict = False
        self.diffs = dict.fromkeys(KINDS, 0)
        self.unknown: set[str] = set()
        self.first: dict[str, tuple[int, int | None]] = {}

    def observe(self, row: Mapping[str, Any], timestamp: int) -> None:
        if timestamp > self.cutoff:
            return
        if row.get("type") == "STATE_SNAPSHOT" or any(row.get(c) is not None for c in STAT_COLUMNS):
            values = {name: row.get(name) for name in STAT_COLUMNS}
            if self.snapshot_time is None or timestamp > self.snapshot_time:
                self.snapshot_time, self.snapshot = timestamp, values
                self.snapshot_conflict = False
            elif timestamp == self.snapshot_time and values != self.snapshot:
                self.snapshot_conflict = True
        event_type = row.get("type")
        kind: str | None = None
        if event_type == "CHAMPION_KILL":
            kind = "kill"
        elif event_type == "BUILDING_KILL":
            if row.get("buildingType") == "TOWER_BUILDING":
                kind = "tower"
            elif not isinstance(row.get("buildingType"), str) or row.get("buildingType") in ("", INVALID_NUMBER):
                self.unknown.add("tower")
        elif event_type == "ELITE_MONSTER_KILL":
            kind = MONSTERS.get(row.get("monsterType"))
            if not isinstance(row.get("monsterType"), str) or row.get("monsterType") in ("", INVALID_NUMBER):
                self.unknown.update(("dragon", "herald", "baron"))
        if kind is None:
            return
        owner = event_owner(row)
        if owner is None:
            self.unknown.add(kind)
        else:
            self.diffs[kind] += 1 if owner == 100 else -1
        side = None if owner is None else (1 if owner == 100 else -1)
        previous = self.first.get(kind)
        if previous is None or timestamp < previous[0]:
            self.first[kind] = (timestamp, side)
        elif timestamp == previous[0] and side != previous[1]:
            self.first[kind] = (timestamp, None)

    def point_reason(self, max_lag: int) -> str | None:
        if self.snapshot is None or self.snapshot_time is None:
            return "missing_snapshot"
        if self.snapshot_conflict:
            return "conflicting_same_time_snapshot"
        if self.cutoff - self.snapshot_time > max_lag:
            return "stale_snapshot"
        gold_difference = 0.0
        for slot in range(1, 11):
            gold = number(self.snapshot.get(f"totalGold_{slot}"))
            if gold is None or gold < 0:
                return "invalid_or_missing_gold"
            gold_difference += gold if slot <= 5 else -gold
        if not math.isfinite(gold_difference):
            return "non_finite_gold_difference"
        return None

    def feature_values(self, suffix: str, coverage_complete: bool) -> dict[str, float | None]:
        assert self.snapshot is not None

        def diff(prefixes: tuple[str, ...]) -> float | None:
            total = 0.0
            for prefix in prefixes:
                for slot in range(1, 11):
                    value = number(self.snapshot.get(f"{prefix}_{slot}"))
                    if value is None or value < 0:
                        return None
                    total += value if slot <= 5 else -value
            return total if math.isfinite(total) else None

        values = {
            f"gold_diff_{suffix}": diff(("totalGold",)),
            f"xp_diff_{suffix}": diff(("xp",)),
            f"cs_diff_{suffix}": diff(("minionsKilled", "jungleMinionsKilled")),
            f"jungle_cs_diff_{suffix}": diff(("jungleMinionsKilled",)),
            f"level_diff_{suffix}": diff(("level",)),
        }
        for kind in KINDS:
            known = coverage_complete and kind not in self.unknown
            values[f"{kind}_diff_{suffix}"] = float(self.diffs[kind]) if known else None
            if kind != "baron":
                name = "blood" if kind == "kill" else kind
                first = self.first.get(kind)
                values[f"first_{name}_side_{suffix}"] = (
                    None if not known else (0.0 if first is None else first[1])
                )
        return values


def extract_match(
    match_id: str,
    events: Iterable[Mapping[str, Any]],
    contract: Mapping[str, Any],
    *,
    coverage_complete: bool,
    input_issues: Iterable[str] = (),
) -> dict[str, Any]:
    """Consume a single match iterator without retaining its event history."""
    windows = {10: _Window(10), 20: _Window(20)}
    fatal = set(input_issues)
    metadata: dict[str, Any] = {}
    end_count = 0
    end_time: int | None = None
    winner: int | None = None
    max_timestamp = -1
    for row in events:
        if row.get("matchId") != match_id:
            fatal.add("inconsistent_match_id")
        if not isinstance(row.get("type"), str) or not row["type"].strip() or row["type"] == INVALID_NUMBER:
            fatal.add("invalid_event_type")
        for field in ("gameStartTimestamp", "gameVersion", "region", "queueId", "mapId", "gameMode"):
            value = row.get(field)
            if value is not None:
                if field in metadata and metadata[field] != value:
                    fatal.add("inconsistent_" + field)
                else:
                    metadata[field] = value
        time = integer(row.get("timestamp"))
        if time is None or time < 0 or time > 9_223_372_036_854_775_807:
            fatal.add("invalid_event_timestamp")
            continue
        max_timestamp = max(max_timestamp, time)
        if row.get("type") == "GAME_END":
            end_count += 1
            end_time = time
            end_winner = integer(row.get("winningTeam"))
            if end_winner not in (100, 200):
                fatal.add("invalid_winner")
            else:
                winner = end_winner
        stated_winner = row.get("winningTeam")
        if stated_winner is not None:
            current = integer(stated_winner)
            if current not in (100, 200):
                fatal.add("invalid_winner")
            elif "winner_seen" in metadata and metadata["winner_seen"] != current:
                fatal.add("inconsistent_winner")
            else:
                metadata["winner_seen"] = current
        for window in windows.values():
            window.observe(row, time)
    start = integer(metadata.get("gameStartTimestamp"))
    if start is None or not 1_000_000_000_000 <= start <= 9_999_999_999_999:
        fatal.add("invalid_game_start_timestamp")
        start = None
    for field in ("gameVersion", "region"):
        if not isinstance(metadata.get(field), str) or not metadata[field].strip() or metadata[field] == INVALID_NUMBER:
            fatal.add("missing_" + field)
    for field, expected in (("queueId", 420), ("mapId", 11), ("gameMode", "CLASSIC")):
        if field in metadata and metadata[field] != expected:
            fatal.add("unexpected_" + field)
    if end_count == 0:
        fatal.add("incomplete_match")
    elif end_count != 1:
        fatal.add("multiple_game_end_events")
    if end_time is not None and max_timestamp > end_time:
        fatal.add("events_after_game_end")
    if not coverage_complete:
        fatal.add("unverified_event_coverage")
    valid = not fatal
    result: dict[str, Any] = {
        "matchId": match_id,
        "game_start_timestamp_ms": start,
        "gameVersion": metadata.get("gameVersion") if isinstance(metadata.get("gameVersion"), str) else None,
        "region": metadata.get("region") if isinstance(metadata.get("region"), str) else None,
        "duration_ms": end_time,
        "win": int(winner == 100) if valid and winner is not None else None,
        "valid_match": valid,
        "quality_flags": sorted(fatal),
    }
    for minutes in (10, 20):
        window = windows[minutes]
        reason = window.point_reason(contract["semantics"]["max_snapshot_lag_ms"])
        reasons = ["invalid_match:" + item for item in sorted(fatal)]
        if end_time is None or end_time < window.cutoff:
            reasons.append("horizon_not_reached")
        if reason is not None:
            reasons.append(reason)
        if minutes == 20 and not result["eligible_10m"]:
            reasons.append("invalid_10m_point")
        result[f"eligible_{minutes}m"] = not reasons
        result[f"exclusion_reasons_{minutes}m"] = reasons
        result[f"snapshot_timestamp_{minutes}_ms"] = window.snapshot_time
        result[f"snapshot_lag_{minutes}_ms"] = (
            window.cutoff - window.snapshot_time if window.snapshot_time is not None else None
        )
        names = contract["models"]["early_10m" if minutes == 10 else "mid_20m"]["required_features"]
        own_names = [name for name in names if name.endswith("_" + str(minutes))]
        values = window.feature_values(str(minutes), coverage_complete) if not reasons else {}
        for name in own_names:
            result[name] = values.get(name)
        if not reasons:
            for kind in sorted(window.unknown):
                result["quality_flags"].append(f"unknown_{kind}_owner_or_category_{minutes}m")
            for name in own_names:
                if result[name] is None:
                    result["quality_flags"].append("missing_or_ambiguous_feature:" + name)
    return result
