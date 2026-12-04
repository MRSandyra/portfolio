from pathlib import Path

import pandas as pd

from flight_analysis.travel_cleaning import prepare_travel_data


FIXTURE_DIR = Path(__file__).parent / "fixtures" / "travel"


def test_preparation_creates_one_row_per_trip_and_excludes_names() -> None:
    data = prepare_travel_data(
        pd.read_csv(FIXTURE_DIR / "flights.csv"),
        pd.read_csv(FIXTURE_DIR / "hotels.csv"),
        pd.read_csv(FIXTURE_DIR / "users.csv"),
    )

    assert len(data.flight_legs) == 6
    assert len(data.trips) == 3
    assert data.trips["travel_code"].is_unique
    assert "name" not in data.trips.columns
    assert "user_name" not in data.trips.columns

    trip = data.trips.set_index("travel_code").loc[1]
    assert trip["trip_days"] == 2
    assert trip["flight_spend_usd"] == 210.0
    assert trip["hotel_spend_usd"] == 100.0
    assert trip["total_trip_spend_usd"] == 310.0
    assert bool(trip["has_hotel"])

    no_hotel = data.trips.set_index("travel_code").loc[3]
    assert no_hotel["hotel_spend_usd"] == 0.0
    assert not bool(no_hotel["has_hotel"])
