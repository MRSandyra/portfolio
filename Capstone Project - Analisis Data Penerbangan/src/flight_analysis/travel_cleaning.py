"""Typed preparation and privacy-conscious trip-level modeling."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class TravelData:
    flight_legs: pd.DataFrame
    hotel_stays: pd.DataFrame
    trips: pd.DataFrame


def prepare_travel_data(
    flights_raw: pd.DataFrame,
    hotels_raw: pd.DataFrame,
    users_raw: pd.DataFrame,
) -> TravelData:
    """Create canonical leg, stay, and one-row-per-round-trip tables."""
    flights = flights_raw.rename(
        columns={
            "travelCode": "travel_code",
            "userCode": "user_code",
            "from": "origin",
            "to": "destination",
            "flightType": "flight_type",
            "price": "fare_usd",
            "time": "flight_time_hours",
            "distance": "distance_km",
        }
    ).copy()
    flights["date"] = pd.to_datetime(flights["date"], format="%m/%d/%Y")
    for column in ("fare_usd", "flight_time_hours", "distance_km"):
        flights[column] = pd.to_numeric(flights[column])
    flights = flights.sort_values(["travel_code", "date"]).reset_index(drop=True)
    flights["route_direction"] = flights["origin"] + " -> " + flights["destination"]
    flights["fare_per_km_usd"] = (flights["fare_usd"] / flights["distance_km"]).round(4)

    hotels = hotels_raw.rename(
        columns={
            "travelCode": "travel_code",
            "userCode": "user_code",
            "name": "hotel_name",
            "place": "hotel_place",
            "days": "hotel_days",
            "price": "hotel_nightly_usd",
            "total": "hotel_spend_usd",
            "date": "hotel_start_date",
        }
    ).copy()
    hotels["hotel_start_date"] = pd.to_datetime(
        hotels["hotel_start_date"], format="%m/%d/%Y"
    )
    for column in ("hotel_days", "hotel_nightly_usd", "hotel_spend_usd"):
        hotels[column] = pd.to_numeric(hotels[column])
    hotels = hotels.sort_values("travel_code").reset_index(drop=True)

    grouped = flights.groupby("travel_code", sort=False)
    trips = grouped.agg(
        user_code=("user_code", "first"),
        origin=("origin", "first"),
        destination=("destination", "first"),
        outbound_date=("date", "first"),
        return_date=("date", "last"),
        flight_type=("flight_type", "first"),
        agency=("agency", "first"),
        flight_spend_usd=("fare_usd", "sum"),
        round_trip_distance_km=("distance_km", "sum"),
        round_trip_flight_hours=("flight_time_hours", "sum"),
    ).reset_index()
    trips["trip_days"] = (trips["return_date"] - trips["outbound_date"]).dt.days
    trips["route"] = trips["origin"] + " - " + trips["destination"]

    hotel_for_join = hotels[
        [
            "travel_code",
            "hotel_name",
            "hotel_place",
            "hotel_days",
            "hotel_nightly_usd",
            "hotel_spend_usd",
        ]
    ]
    users_for_join = users_raw[["code", "company", "gender", "age"]].rename(
        columns={"code": "user_code"}
    )
    trips = trips.merge(hotel_for_join, on="travel_code", how="left").merge(
        users_for_join, on="user_code", how="left"
    )
    trips["has_hotel"] = trips["hotel_spend_usd"].notna()
    trips["hotel_spend_usd"] = trips["hotel_spend_usd"].fillna(0.0)
    trips["total_trip_spend_usd"] = (
        trips["flight_spend_usd"] + trips["hotel_spend_usd"]
    ).round(2)
    trips["outbound_year"] = trips["outbound_date"].dt.year
    trips["outbound_month"] = trips["outbound_date"].dt.to_period("M").astype(str)
    trips["age"] = pd.to_numeric(trips["age"])
    return TravelData(
        flight_legs=flights,
        hotel_stays=hotels,
        trips=trips.sort_values(["outbound_date", "travel_code"]).reset_index(drop=True),
    )
