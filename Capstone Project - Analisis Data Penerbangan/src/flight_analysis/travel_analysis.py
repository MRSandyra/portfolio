"""Trip-level business analysis for the synthetic corporate travel dataset."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class TravelAnalysisTables:
    kpis: pd.DataFrame
    flight_classes: pd.DataFrame
    agencies: pd.DataFrame
    companies: pd.DataFrame
    hotels: pd.DataFrame
    routes: pd.DataFrame
    monthly: pd.DataFrame


def build_travel_analysis(
    flight_legs: pd.DataFrame,
    hotel_stays: pd.DataFrame,
    trips: pd.DataFrame,
) -> TravelAnalysisTables:
    total_flight_spend = float(flight_legs["fare_usd"].sum())
    total_hotel_spend = float(hotel_stays["hotel_spend_usd"].sum())
    total_travel_spend = float(trips["total_trip_spend_usd"].sum())
    kpis = pd.DataFrame(
        [
            ("round_trip_count", len(trips), "Unique round trips; one row per travel code."),
            ("flight_leg_count", len(flight_legs), "Outbound and return flight legs."),
            ("active_traveler_count", trips["user_code"].nunique(), "Users with at least one trip."),
            ("flight_spend_usd", round(total_flight_spend, 2), "Sum of flight-leg fares."),
            ("hotel_spend_usd", round(total_hotel_spend, 2), "Sum of linked hotel stays."),
            ("total_travel_spend_usd", round(total_travel_spend, 2), "Flight plus hotel spend."),
            ("median_trip_spend_usd", round(float(trips["total_trip_spend_usd"].median()), 2), "Median round-trip spend."),
            ("hotel_attachment_share", round(float(trips["has_hotel"].mean()), 4), "Share of round trips with a hotel record."),
            ("start_date", trips["outbound_date"].min().date().isoformat(), "First outbound date."),
            ("end_date", trips["return_date"].max().date().isoformat(), "Last return date."),
        ],
        columns=["metric", "value", "definition"],
    )

    flight_classes = (
        flight_legs.groupby("flight_type", as_index=False)
        .agg(
            leg_count=("travel_code", "size"),
            spend_usd=("fare_usd", "sum"),
            median_fare_usd=("fare_usd", "median"),
            median_fare_per_km_usd=("fare_per_km_usd", "median"),
        )
        .sort_values("spend_usd", ascending=False)
        .reset_index(drop=True)
    )
    flight_classes["leg_share"] = (
        flight_classes["leg_count"] / len(flight_legs)
    ).round(4)
    flight_classes["spend_share"] = (
        flight_classes["spend_usd"] / total_flight_spend
    ).round(4)

    agency_base = (
        flight_legs.groupby("agency", as_index=False)
        .agg(
            leg_count=("travel_code", "size"),
            spend_usd=("fare_usd", "sum"),
            median_fare_usd=("fare_usd", "median"),
            median_fare_per_km_usd=("fare_per_km_usd", "median"),
        )
    )
    strata = (
        flight_legs.groupby(
            ["route_direction", "flight_type", "agency"], as_index=False
        )
        .agg(leg_count=("travel_code", "size"), median_fare_usd=("fare_usd", "median"))
    )
    strata["agency_count"] = strata.groupby(
        ["route_direction", "flight_type"]
    )["agency"].transform("nunique")
    matched = strata[strata["agency_count"] >= 2].copy()
    matched["lowest_agency_median_usd"] = matched.groupby(
        ["route_direction", "flight_type"]
    )["median_fare_usd"].transform("min")
    matched["gap_to_lowest_median_usd"] = (
        matched["median_fare_usd"] - matched["lowest_agency_median_usd"]
    )
    matched["weighted_gap_usd"] = (
        matched["gap_to_lowest_median_usd"] * matched["leg_count"]
    )
    agency_benchmark = (
        matched.groupby("agency", as_index=False)
        .agg(
            matched_leg_count=("leg_count", "sum"),
            matched_strata_count=("gap_to_lowest_median_usd", "size"),
            historical_benchmark_gap_usd=("weighted_gap_usd", "sum"),
            median_stratum_gap_usd=("gap_to_lowest_median_usd", "median"),
        )
    )
    agency_benchmark["benchmark_gap_per_leg_usd"] = (
        agency_benchmark["historical_benchmark_gap_usd"]
        / agency_benchmark["matched_leg_count"]
    )
    agencies = (
        agency_base.merge(agency_benchmark, on="agency", how="left")
        .sort_values("benchmark_gap_per_leg_usd", ascending=False)
        .reset_index(drop=True)
    )
    agencies["matched_leg_share"] = (
        agencies["matched_leg_count"] / agencies["leg_count"]
    ).round(4)

    companies = (
        trips.groupby("company", as_index=False)
        .agg(
            trip_count=("travel_code", "size"),
            active_travelers=("user_code", "nunique"),
            total_spend_usd=("total_trip_spend_usd", "sum"),
            median_trip_spend_usd=("total_trip_spend_usd", "median"),
        )
        .sort_values("total_spend_usd", ascending=False)
        .reset_index(drop=True)
    )
    companies["spend_share"] = (
        companies["total_spend_usd"] / total_travel_spend
    ).round(4)
    companies["spend_per_active_traveler_usd"] = (
        companies["total_spend_usd"] / companies["active_travelers"]
    ).round(2)

    hotels = (
        hotel_stays.groupby("hotel_place", as_index=False)
        .agg(
            stay_count=("travel_code", "size"),
            spend_usd=("hotel_spend_usd", "sum"),
            median_nightly_usd=("hotel_nightly_usd", "median"),
            median_stay_days=("hotel_days", "median"),
        )
        .sort_values("spend_usd", ascending=False)
        .reset_index(drop=True)
    )
    hotels["spend_share"] = (hotels["spend_usd"] / total_hotel_spend).round(4)

    routes = (
        trips.groupby(["route", "origin", "destination"], as_index=False)
        .agg(
            trip_count=("travel_code", "size"),
            traveler_count=("user_code", "nunique"),
            total_spend_usd=("total_trip_spend_usd", "sum"),
            median_trip_spend_usd=("total_trip_spend_usd", "median"),
            hotel_attachment_share=("has_hotel", "mean"),
        )
        .sort_values("total_spend_usd", ascending=False)
        .reset_index(drop=True)
    )

    monthly = (
        trips.groupby("outbound_month", as_index=False)
        .agg(
            trip_count=("travel_code", "size"),
            flight_spend_usd=("flight_spend_usd", "sum"),
            hotel_spend_usd=("hotel_spend_usd", "sum"),
            total_spend_usd=("total_trip_spend_usd", "sum"),
        )
        .sort_values("outbound_month")
        .reset_index(drop=True)
    )
    return TravelAnalysisTables(
        kpis=kpis,
        flight_classes=flight_classes,
        agencies=agencies,
        companies=companies,
        hotels=hotels,
        routes=routes,
        monthly=monthly,
    )


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def render_travel_executive_summary(
    trips: pd.DataFrame,
    tables: TravelAnalysisTables,
) -> str:
    first_class = tables.flight_classes.loc[
        tables.flight_classes["flight_type"].eq("firstClass")
    ].iloc[0]
    agency_gap = tables.agencies.iloc[0]
    top_hotels = tables.hotels.head(2)
    top_hotel_names = " and ".join(top_hotels["hotel_place"].tolist())
    top_hotel_share = float(top_hotels["spend_share"].sum())
    date_start = trips["outbound_date"].min().date().isoformat()
    date_end = trips["return_date"].max().date().isoformat()
    total_spend = float(trips["total_trip_spend_usd"].sum())

    return f"""# Executive Summary

## Business question

Where should a corporate travel program focus its first policy and supplier reviews to reduce simulated travel spend without confusing activity volume with savings?

## Decision context

This analysis uses a synthetic corporate-travel dataset with **{len(trips):,} round trips** from **{date_start} to {date_end}** and **${total_spend:,.0f}** in combined flight and hotel spend. Every trip has two consistent flight legs, all foreign keys resolve, and hotel records reconcile to trip dates and durations.

## Key insights and recommendations

1. **Cabin mix:** first-class legs represent {_pct(float(first_class.leg_share))} of flight legs but {_pct(float(first_class.spend_share))} of flight spend.
   - **Recommendation:** review first-class eligibility and approval rules before applying broad fare cuts. Measure exceptions by trip purpose and employee role in a future operational dataset.
   - **Limitation:** the synthetic source has no trip purpose, employee level, approval status, or service requirement, so it cannot determine which first-class trips were justified.

2. **Matched agency benchmark:** {agency_gap.agency} has the largest route-and-class-controlled median benchmark gap at **${agency_gap.benchmark_gap_per_leg_usd:,.2f} per matched leg**, or **${agency_gap.historical_benchmark_gap_usd:,.0f}** across the historical synthetic legs.
   - **Recommendation:** begin a supplier review with {agency_gap.agency} first-class quotes and validate comparable availability and service before negotiating or changing share.
   - **Limitation:** this benchmark is not a savings forecast. It compares historical medians and does not include capacity, schedule quality, negotiated terms, cancellations, or service levels.

3. **Hotel concentration:** {top_hotel_names} account for {_pct(top_hotel_share)} of hotel spend.
   - **Recommendation:** prioritize these two destinations for negotiated-rate or preferred-hotel analysis, using stay volume and nightly rate as the starting evidence.
   - **Limitation:** the source has no room type, occupancy, hotel rating, availability, cancellation, or negotiated-rate fields.

4. **Data grain and controls:** all **{len(trips):,}** trip records reconcile to two flight legs and valid user keys; hotel stays also match outbound date and trip duration.
   - **Recommendation:** use the trip-level table for spend decisions and retain leg-level data only for route, class, and agency benchmarking.
   - **Limitation:** the dataset is synthetic. It demonstrates analytical method and data controls, not a recommendation for a real company.

## Next decision

For a portfolio case study, model a first-class approval scenario and a supplier-negotiation scenario against this validated baseline. For a real deployment, obtain operational fields for trip purpose, traveler role, negotiated rates, availability, cancellations, and policy approval before estimating savings.
"""

