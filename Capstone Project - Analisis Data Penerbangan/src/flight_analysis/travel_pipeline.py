"""Primary multi-source pipeline for the licensed synthetic travel dataset."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd

from flight_analysis.travel_analysis import (
    build_travel_analysis,
    render_travel_executive_summary,
)
from flight_analysis.travel_cleaning import prepare_travel_data
from flight_analysis.travel_quality import audit_travel_sources
from flight_analysis.travel_visualization import create_travel_charts


SOURCE_URL = "https://www.kaggle.com/datasets/leomauro/argodatathon2019"
LICENSE_NAME = "CC BY 4.0"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"

GENERATED_FILES = (
    "trip_summary.csv",
    "cleaned_flight_legs.csv",
    "cleaned_hotel_stays.csv",
    "quality_report.json",
    "source_manifest.json",
    "kpis.csv",
    "flight_class_summary.csv",
    "agency_benchmark.csv",
    "company_summary.csv",
    "hotel_summary.csv",
    "route_summary.csv",
    "monthly_summary.csv",
    "EXECUTIVE_SUMMARY.md",
    "charts/flight_class_mix.png",
    "charts/agency_benchmark_gap.png",
    "charts/hotel_spend_by_destination.png",
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def _clean_outputs(output_dir: Path) -> None:
    for relative in GENERATED_FILES:
        target = output_dir / relative
        if target.is_file():
            target.unlink()


def run_travel_pipeline(
    flights_path: Path,
    hotels_path: Path,
    users_path: Path,
    output_dir: Path,
    clean_output: bool = False,
) -> dict[str, object]:
    source_paths = {
        "flights": flights_path.resolve(),
        "hotels": hotels_path.resolve(),
        "users": users_path.resolve(),
    }
    missing_files = [str(path) for path in source_paths.values() if not path.is_file()]
    if missing_files:
        raise FileNotFoundError(f"Missing source file(s): {', '.join(missing_files)}")

    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    if clean_output:
        _clean_outputs(output_dir)

    flights_raw = pd.read_csv(source_paths["flights"], low_memory=False)
    hotels_raw = pd.read_csv(source_paths["hotels"], low_memory=False)
    users_raw = pd.read_csv(source_paths["users"], low_memory=False)
    quality = audit_travel_sources(flights_raw, hotels_raw, users_raw)
    if quality.has_errors:
        failures = [
            check.name
            for check in quality.checks
            if check.status == "fail" and check.severity == "error"
        ]
        raise ValueError(f"Source quality gate failed: {', '.join(failures)}")

    data = prepare_travel_data(flights_raw, hotels_raw, users_raw)
    tables = build_travel_analysis(data.flight_legs, data.hotel_stays, data.trips)

    data.trips.to_csv(output_dir / "trip_summary.csv", index=False)
    data.flight_legs.to_csv(output_dir / "cleaned_flight_legs.csv", index=False)
    data.hotel_stays.to_csv(output_dir / "cleaned_hotel_stays.csv", index=False)
    tables.kpis.to_csv(output_dir / "kpis.csv", index=False)
    tables.flight_classes.to_csv(output_dir / "flight_class_summary.csv", index=False)
    tables.agencies.to_csv(output_dir / "agency_benchmark.csv", index=False)
    tables.companies.to_csv(output_dir / "company_summary.csv", index=False)
    tables.hotels.to_csv(output_dir / "hotel_summary.csv", index=False)
    tables.routes.to_csv(output_dir / "route_summary.csv", index=False)
    tables.monthly.to_csv(output_dir / "monthly_summary.csv", index=False)

    (output_dir / "quality_report.json").write_text(
        json.dumps(quality.to_dict(), indent=2), encoding="utf-8"
    )
    manifest = {
        "dataset": "Travel Dataset - Datathon 2019",
        "publisher": "Leonardo Moraes",
        "source_url": SOURCE_URL,
        "license": {"name": LICENSE_NAME, "url": LICENSE_URL},
        "files": {
            name: {
                "filename": path.name,
                "bytes": path.stat().st_size,
                "sha256": _sha256(path),
            }
            for name, path in source_paths.items()
        },
    }
    (output_dir / "source_manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    (output_dir / "EXECUTIVE_SUMMARY.md").write_text(
        render_travel_executive_summary(data.trips, tables), encoding="utf-8"
    )
    chart_paths = create_travel_charts(
        tables.flight_classes, tables.agencies, tables.hotels, output_dir / "charts"
    )
    return {
        "round_trips": len(data.trips),
        "flight_legs": len(data.flight_legs),
        "hotel_stays": len(data.hotel_stays),
        "users": len(users_raw),
        "output_dir": str(output_dir),
        "charts": [str(path) for path in chart_paths],
    }
