import json
from pathlib import Path

import pandas as pd

from flight_analysis.travel_pipeline import run_travel_pipeline


def test_travel_pipeline_smoke_creates_decision_outputs(tmp_path: Path) -> None:
    fixture = Path(__file__).parent / "fixtures" / "travel"
    output = tmp_path / "travel-artifacts"
    result = run_travel_pipeline(
        fixture / "flights.csv",
        fixture / "hotels.csv",
        fixture / "users.csv",
        output,
        clean_output=True,
    )

    assert result["round_trips"] == 3
    assert result["flight_legs"] == 6
    assert result["hotel_stays"] == 2
    expected = {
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
    }
    assert expected.issubset({path.name for path in output.iterdir()})
    assert len(list((output / "charts").glob("*.png"))) == 3

    report = json.loads((output / "quality_report.json").read_text(encoding="utf-8"))
    assert all(check["status"] == "pass" for check in report["checks"])
    assert "name" not in pd.read_csv(output / "trip_summary.csv").columns
