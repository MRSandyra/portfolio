"""Small hand-calculated v2 fixtures. Never load a real cohort."""

from copy import deepcopy

import pytest

from lol_analytics.training_v2.features import event_owner, extract_match, integer
from lol_analytics.training_v2.governance import load_bundle


@pytest.fixture(scope="module")
def contract():
    return load_bundle()["contract"]


def event(timestamp, kind, **extra):
    return {
        "matchId": "synthetic-v2", "eventId": timestamp,
        "gameStartTimestamp": 1_742_000_000_000, "gameVersion": "15.7.1",
        "region": "fixture", "timestamp": timestamp, "type": kind, **extra,
    }


def snapshot(timestamp):
    row = event(timestamp, "STATE_SNAPSHOT")
    for slot in range(1, 11):
        blue = slot <= 5
        for prefix, left, right in (
            ("totalGold", 1000, 800), ("xp", 100, 80),
            ("minionsKilled", 10, 8), ("jungleMinionsKilled", 4, 2), ("level", 7, 6),
        ):
            row[f"{prefix}_{slot}"] = left if blue else right
    return row


def complete_events():
    return [snapshot(600_000), snapshot(1_200_000), event(1_800_000, "GAME_END", winningTeam=100)]


def extract(rows, contract, **kwargs):
    return extract_match("synthetic-v2", iter(rows), contract, coverage_complete=True, **kwargs)


def test_hand_calculated_statistics_and_observed_zero(contract):
    row = extract(complete_events(), contract)
    assert row["valid_match"] and row["eligible_10m"] and row["eligible_20m"]
    assert row["win"] == 1
    for minute in (10, 20):
        assert [row[f"{name}_diff_{minute}"] for name in ("gold", "xp", "cs", "jungle_cs", "level")] == [1000, 100, 20, 10, 5]
        assert row[f"tower_diff_{minute}"] == 0
        assert row[f"first_dragon_side_{minute}"] == 0
        assert row[f"snapshot_lag_{minute}_ms"] == 0
    for model in contract["models"].values():
        assert set(model["required_features"]).issubset(row)


def test_future_snapshot_and_objective_cannot_change_ten_minute_features(contract):
    rows = complete_events()
    future = snapshot(600_001)
    future["totalGold_1"] = 1_000_000
    rows += [future, event(600_001, "CHAMPION_KILL", killerTeamId=200, victimId=1)]
    row = extract(rows, contract)
    assert row["gold_diff_10"] == 1000 and row["kill_diff_10"] == 0
    assert row["snapshot_timestamp_10_ms"] == 600_000
    assert row["kill_diff_20"] == -1


@pytest.mark.parametrize("lag,eligible", [(29_999, True), (30_000, True), (30_001, False)])
def test_snapshot_freshness_boundary(contract, lag, eligible):
    rows = complete_events()
    rows[0] = snapshot(600_000 - lag)
    row = extract(rows, contract)
    assert row["eligible_10m"] is eligible
    assert row["snapshot_lag_10_ms"] == lag
    if not eligible:
        assert row["gold_diff_10"] is None
        assert not row["eligible_20m"]
        assert "invalid_10m_point" in row["exclusion_reasons_20m"]


@pytest.mark.parametrize("column", ["xp_1", "minionsKilled_6", "jungleMinionsKilled_4", "level_10"])
def test_missing_statistics_preserve_null_instead_of_zero(contract, column):
    rows = complete_events()
    rows[0][column] = None
    row = extract(rows, contract)
    assert row["eligible_10m"]
    feature = {
        "xp_1": "xp_diff_10", "minionsKilled_6": "cs_diff_10",
        "jungleMinionsKilled_4": "jungle_cs_diff_10", "level_10": "level_diff_10",
    }[column]
    assert row[feature] is None
    assert "missing_or_ambiguous_feature:" + feature in row["quality_flags"]


@pytest.mark.parametrize("value", [None, -1, float("nan"), float("inf"), "1000", True])
def test_all_ten_gold_values_must_be_finite_nonnegative_numbers(contract, value):
    rows = complete_events()
    rows[0]["totalGold_10"] = value
    row = extract(rows, contract)
    assert not row["eligible_10m"]
    assert "invalid_or_missing_gold" in row["exclusion_reasons_10m"]


def test_conflicting_statistics_at_same_timestamp_invalidate_point(contract):
    rows = complete_events()
    other = deepcopy(rows[0])
    other["eventId"] = 99
    other["xp_1"] += 1
    rows.append(other)
    row = extract(rows, contract)
    assert not row["eligible_10m"]
    assert "conflicting_same_time_snapshot" in row["exclusion_reasons_10m"]


def test_tower_only_and_destroyed_structure_side(contract):
    rows = complete_events() + [
        event(400_000, "BUILDING_KILL", buildingType="INHIBITOR_BUILDING", teamId=100),
        event(500_000, "BUILDING_KILL", buildingType="TOWER_BUILDING", teamId=200),
    ]
    row = extract(rows, contract)
    assert row["tower_diff_10"] == 1 and row["first_tower_side_10"] == 1


@pytest.mark.parametrize("extra", [
    {}, {"killerTeamId": 100, "teamId": 100},
    {"killerTeamId": 100, "killerId": 8},
])
def test_unknown_or_conflicting_tower_owner_is_null(contract, extra):
    row = extract(complete_events() + [event(500_000, "BUILDING_KILL", buildingType="TOWER_BUILDING", **extra)], contract)
    assert row["eligible_10m"]
    assert row["tower_diff_10"] is None and row["first_tower_side_10"] is None


def test_unknown_monster_owner_and_unknown_category_are_not_zero(contract):
    row = extract(complete_events() + [event(500_000, "ELITE_MONSTER_KILL", monsterType="DRAGON")], contract)
    assert row["dragon_diff_10"] is None and row["first_dragon_side_10"] is None
    assert row["herald_diff_10"] == 0
    row = extract(complete_events() + [event(500_000, "ELITE_MONSTER_KILL", killerTeamId=100)], contract)
    assert all(row[f"{name}_diff_10"] is None for name in ("dragon", "herald", "baron"))


def test_same_time_first_events_on_opposite_sides_are_ambiguous(contract):
    rows = complete_events() + [
        event(500_000, "CHAMPION_KILL", eventId=2, killerTeamId=100, victimId=6),
        event(500_000, "CHAMPION_KILL", eventId=3, killerTeamId=200, victimId=1),
    ]
    row = extract(rows, contract)
    assert row["kill_diff_10"] == 0 and row["first_blood_side_10"] is None


@pytest.mark.parametrize("duration,early,mid", [(599_999, False, False), (600_000, True, False), (1_199_999, True, False), (1_200_000, True, True)])
def test_short_match_horizon_eligibility(contract, duration, early, mid):
    rows = [snapshot(600_000)] if duration >= 600_000 else []
    if duration >= 1_200_000:
        rows.append(snapshot(1_200_000))
    rows.append(event(duration, "GAME_END", winningTeam=200))
    row = extract(rows, contract)
    assert row["eligible_10m"] is early and row["eligible_20m"] is mid
    assert row["win"] == 0
    if not mid:
        assert row["gold_diff_20"] is None


@pytest.mark.parametrize("kind", ["incomplete", "multiple_end", "winner", "metadata", "after_end", "timestamp", "queue", "event_type"])
def test_invalid_match_is_reported_and_cannot_become_training_row(contract, kind):
    rows = complete_events()
    if kind == "incomplete":
        rows.pop()
    elif kind == "multiple_end":
        rows.append(event(1_800_001, "GAME_END", winningTeam=100))
    elif kind == "winner":
        rows[0]["winningTeam"] = 200
    elif kind == "metadata":
        rows[0]["gameStartTimestamp"] += 1
    elif kind == "after_end":
        rows.append(event(1_800_001, "CHAMPION_KILL", killerTeamId=100))
    elif kind == "timestamp":
        rows[0]["timestamp"] = -1
    elif kind == "queue":
        rows[0]["queueId"] = 450
    else:
        rows[0]["type"] = None
    row = extract(rows, contract)
    assert not row["valid_match"] and row["win"] is None
    assert not row["eligible_10m"] and not row["eligible_20m"]
    assert row["quality_flags"]


def test_coverage_cannot_be_inferred_from_game_end_alone(contract):
    row = extract_match("synthetic-v2", complete_events(), contract, coverage_complete=False)
    assert not row["valid_match"]
    assert "unverified_event_coverage" in row["quality_flags"]
    assert row["dragon_diff_10"] is None


def test_integer_ids_above_float_precision_are_not_rounded():
    value = 9_007_199_254_740_993
    assert integer(value) == value
    assert event_owner(event(1, "CHAMPION_KILL", victimId=7)) == 100


def test_bad_metadata_retains_stable_nullable_output_schema(contract):
    rows = complete_events()
    for row in rows:
        row["region"] = 100
    result = extract(rows, contract)
    assert not result["valid_match"]
    assert result["region"] is None
