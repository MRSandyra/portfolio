from pathlib import Path

import pandas as pd

from flight_analysis.travel_quality import audit_travel_sources


FIXTURE_DIR = Path(__file__).parent / "fixtures" / "travel"


def _sources() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    return (
        pd.read_csv(FIXTURE_DIR / "flights.csv"),
        pd.read_csv(FIXTURE_DIR / "hotels.csv"),
        pd.read_csv(FIXTURE_DIR / "users.csv"),
    )


def test_quality_contract_accepts_consistent_three_source_fixture() -> None:
    report = audit_travel_sources(*_sources())

    assert not report.has_errors
    assert all(check.status == "pass" for check in report.checks)


def test_quality_contract_detects_duplicates_invalid_fares_and_date_logic() -> None:
    flights, hotels, users = _sources()
    flights.loc[0, "price"] = -1
    flights = pd.concat([flights, flights.iloc[[1]]], ignore_index=True)
    hotels.loc[0, "days"] = 3

    checks = {
        check.name: check
        for check in audit_travel_sources(flights, hotels, users).checks
    }

    assert checks["duplicates"].count == 1
    assert checks["numeric_ranges"].details["invalid_flight_price"] == 1
    assert checks["hotel_total_logic"].count == 1
    assert checks["round_trip_logic"].details["not_two_legs"] == 1
    assert checks["hotel_trip_date_logic"].details["hotel_days_mismatch"] == 1


def test_quality_contract_fails_fast_on_missing_schema() -> None:
    flights, hotels, users = _sources()
    report = audit_travel_sources(flights.drop(columns="price"), hotels, users)

    assert report.has_errors
    assert report.checks[0].details["flights"] == ["price"]
    assert len(report.checks) == 1
