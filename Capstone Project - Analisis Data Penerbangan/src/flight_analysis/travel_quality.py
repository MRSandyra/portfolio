"""Quality contract for the Travel Dataset - Datathon 2019 package."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np
import pandas as pd


FLIGHT_COLUMNS = (
    "travelCode",
    "userCode",
    "from",
    "to",
    "flightType",
    "price",
    "time",
    "distance",
    "agency",
    "date",
)
HOTEL_COLUMNS = (
    "travelCode",
    "userCode",
    "name",
    "place",
    "days",
    "price",
    "total",
    "date",
)
USER_COLUMNS = ("code", "company", "name", "gender", "age")

EXPECTED_FLIGHT_TYPES = {"economic", "premium", "firstClass"}
EXPECTED_AGENCIES = {"Rainbow", "CloudFy", "FlyingDrops"}
EXPECTED_GENDERS = {"male", "female", "none"}


@dataclass(frozen=True)
class TravelQualityCheck:
    name: str
    status: str
    severity: str
    count: int
    message: str
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class TravelQualityReport:
    checks: tuple[TravelQualityCheck, ...]
    rows: dict[str, int]

    @property
    def has_errors(self) -> bool:
        return any(
            check.status == "fail" and check.severity == "error"
            for check in self.checks
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "rows": self.rows,
            "checks": [asdict(check) for check in self.checks],
        }


def _check(
    name: str,
    count: int,
    message: str,
    *,
    severity: str = "error",
    details: dict[str, Any] | None = None,
) -> TravelQualityCheck:
    return TravelQualityCheck(
        name=name,
        status="pass" if count == 0 else "fail",
        severity=severity,
        count=int(count),
        message=message,
        details=details or {},
    )


def _missing_schema(frame: pd.DataFrame, required: tuple[str, ...]) -> list[str]:
    return sorted(set(required) - set(frame.columns))


def audit_travel_sources(
    flights: pd.DataFrame,
    hotels: pd.DataFrame,
    users: pd.DataFrame,
) -> TravelQualityReport:
    """Validate the three source tables and every documented relationship."""
    rows = {"flights": len(flights), "hotels": len(hotels), "users": len(users)}
    schema_details = {
        "flights": _missing_schema(flights, FLIGHT_COLUMNS),
        "hotels": _missing_schema(hotels, HOTEL_COLUMNS),
        "users": _missing_schema(users, USER_COLUMNS),
    }
    missing_schema_count = sum(len(value) for value in schema_details.values())
    checks: list[TravelQualityCheck] = [
        _check(
            "schema",
            missing_schema_count,
            "All three source files must contain the documented columns.",
            details=schema_details,
        )
    ]
    if missing_schema_count:
        return TravelQualityReport(checks=tuple(checks), rows=rows)

    duplicate_details = {
        "flights": int(flights.duplicated().sum()),
        "hotels": int(hotels.duplicated().sum()),
        "users": int(users.duplicated().sum()),
    }
    checks.append(
        _check(
            "duplicates",
            sum(duplicate_details.values()),
            "Source rows must be unique within each file.",
            details=duplicate_details,
        )
    )

    missing_details = {
        "flights": int(flights[list(FLIGHT_COLUMNS)].isna().sum().sum()),
        "hotels": int(hotels[list(HOTEL_COLUMNS)].isna().sum().sum()),
        "users": int(users[list(USER_COLUMNS)].isna().sum().sum()),
    }
    checks.append(
        _check(
            "missing_fields",
            sum(missing_details.values()),
            "Required fields must not be missing.",
            details=missing_details,
        )
    )

    flights_date = pd.to_datetime(flights["date"], format="%m/%d/%Y", errors="coerce")
    hotels_date = pd.to_datetime(hotels["date"], format="%m/%d/%Y", errors="coerce")
    date_details = {
        "invalid_flight_dates": int(flights_date.isna().sum()),
        "invalid_hotel_dates": int(hotels_date.isna().sum()),
    }
    checks.append(
        _check(
            "date_format",
            sum(date_details.values()),
            "Flight and hotel dates must use a valid MM/DD/YYYY calendar date.",
            details=date_details,
        )
    )

    flight_price = pd.to_numeric(flights["price"], errors="coerce")
    flight_time = pd.to_numeric(flights["time"], errors="coerce")
    flight_distance = pd.to_numeric(flights["distance"], errors="coerce")
    hotel_days = pd.to_numeric(hotels["days"], errors="coerce")
    hotel_price = pd.to_numeric(hotels["price"], errors="coerce")
    hotel_total = pd.to_numeric(hotels["total"], errors="coerce")
    age = pd.to_numeric(users["age"], errors="coerce")
    numeric_details = {
        "invalid_flight_price": int((flight_price.isna() | flight_price.le(0)).sum()),
        "invalid_flight_time": int((flight_time.isna() | flight_time.le(0)).sum()),
        "invalid_flight_distance": int(
            (flight_distance.isna() | flight_distance.le(0)).sum()
        ),
        "invalid_hotel_days": int((hotel_days.isna() | hotel_days.le(0)).sum()),
        "invalid_hotel_price": int((hotel_price.isna() | hotel_price.le(0)).sum()),
        "invalid_hotel_total": int((hotel_total.isna() | hotel_total.le(0)).sum()),
        "invalid_user_age": int((age.isna() | ~age.between(18, 100)).sum()),
    }
    checks.append(
        _check(
            "numeric_ranges",
            sum(numeric_details.values()),
            "Prices, durations, distances, stay days, totals, and ages must be valid.",
            details=numeric_details,
        )
    )

    total_mismatch = int(
        (~np.isclose(hotel_total, hotel_price * hotel_days, atol=0.01)).sum()
    )
    checks.append(
        _check(
            "hotel_total_logic",
            total_mismatch,
            "Hotel total must equal nightly price multiplied by stay days.",
        )
    )

    domain_details = {
        "unexpected_flight_type": int(
            (~flights["flightType"].isin(EXPECTED_FLIGHT_TYPES)).sum()
        ),
        "unexpected_agency": int((~flights["agency"].isin(EXPECTED_AGENCIES)).sum()),
        "unexpected_gender": int((~users["gender"].isin(EXPECTED_GENDERS)).sum()),
    }
    checks.append(
        _check(
            "category_domains",
            sum(domain_details.values()),
            "Categorical values must remain inside the documented source domains.",
            details=domain_details,
        )
    )

    user_key_duplicates = int(users["code"].duplicated().sum())
    hotel_key_duplicates = int(hotels["travelCode"].duplicated().sum())
    checks.append(
        _check(
            "primary_keys",
            user_key_duplicates + hotel_key_duplicates,
            "User codes and hotel travel codes must be unique in their master tables.",
            details={
                "duplicate_user_codes": user_key_duplicates,
                "duplicate_hotel_travel_codes": hotel_key_duplicates,
            },
        )
    )

    flight_user_missing = int((~flights["userCode"].isin(users["code"])).sum())
    hotel_user_missing = int((~hotels["userCode"].isin(users["code"])).sum())
    hotel_trip_missing = int((~hotels["travelCode"].isin(flights["travelCode"])).sum())
    trip_user = flights.groupby("travelCode")["userCode"].first()
    hotel_user_mismatch = int(
        (
            hotels.set_index("travelCode")["userCode"]
            != trip_user.reindex(hotels["travelCode"]).to_numpy()
        ).sum()
    )
    fk_details = {
        "flight_users_missing_master": flight_user_missing,
        "hotel_users_missing_master": hotel_user_missing,
        "hotel_trips_missing_flights": hotel_trip_missing,
        "hotel_trip_user_mismatch": hotel_user_mismatch,
    }
    checks.append(
        _check(
            "foreign_keys",
            sum(fk_details.values()),
            "All travel and user foreign keys must resolve consistently.",
            details=fk_details,
        )
    )

    ordered = flights.assign(_date=flights_date).sort_values(["travelCode", "_date"])
    grouped = ordered.groupby("travelCode", sort=False)
    trip_core = grouped.agg(
        legs=("travelCode", "size"),
        user_count=("userCode", "nunique"),
        flight_type_count=("flightType", "nunique"),
        agency_count=("agency", "nunique"),
        origin=("from", "first"),
        destination=("to", "first"),
        return_origin=("from", "last"),
        return_destination=("to", "last"),
        outbound_date=("_date", "first"),
        return_date=("_date", "last"),
    ).reset_index()
    trip_core["duration_days"] = (
        trip_core["return_date"] - trip_core["outbound_date"]
    ).dt.days
    trip_details = {
        "not_two_legs": int(trip_core["legs"].ne(2).sum()),
        "multiple_users": int(trip_core["user_count"].ne(1).sum()),
        "multiple_flight_types": int(trip_core["flight_type_count"].ne(1).sum()),
        "multiple_agencies": int(trip_core["agency_count"].ne(1).sum()),
        "route_not_reversed": int(
            (~(
                trip_core["origin"].eq(trip_core["return_destination"])
                & trip_core["destination"].eq(trip_core["return_origin"])
            )).sum()
        ),
        "nonpositive_trip_duration": int(trip_core["duration_days"].le(0).sum()),
    }
    checks.append(
        _check(
            "round_trip_logic",
            sum(trip_details.values()),
            "Each travel code must describe one consistent outbound and return pair.",
            details=trip_details,
        )
    )

    hotel_logic = hotels.assign(_hotel_date=hotels_date).merge(
        trip_core[["travelCode", "outbound_date", "duration_days"]],
        on="travelCode",
        how="left",
    )
    hotel_date_mismatch = int(
        hotel_logic["_hotel_date"].ne(hotel_logic["outbound_date"]).sum()
    )
    hotel_days_mismatch = int(
        pd.to_numeric(hotel_logic["days"], errors="coerce")
        .ne(hotel_logic["duration_days"])
        .sum()
    )
    checks.append(
        _check(
            "hotel_trip_date_logic",
            hotel_date_mismatch + hotel_days_mismatch,
            "Hotel stay date and days must align with the linked round trip.",
            details={
                "hotel_start_mismatch": hotel_date_mismatch,
                "hotel_days_mismatch": hotel_days_mismatch,
            },
        )
    )

    return TravelQualityReport(checks=tuple(checks), rows=rows)

