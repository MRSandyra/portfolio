# Corporate Travel Spend Analysis

A recruiter-facing Data Analyst project that turns three related synthetic source tables into an auditable trip-level spend model. The workflow separates source validation, cleaning, feature engineering, business analysis, visualization, and executive reporting.

## Business question

Where should a corporate travel program focus its first policy and supplier reviews to reduce travel spend without treating activity volume or a historical benchmark as guaranteed savings?

## What the project demonstrates

- a strict data contract across flights, hotels, and users;
- primary-key, foreign-key, round-trip, hotel-date, and arithmetic reconciliation;
- privacy-conscious trip modeling that excludes traveler names from derived outputs;
- route-and-cabin-controlled agency comparisons instead of raw fare rankings;
- bounded recommendations paired with assumptions and decision limits;
- pinned dependencies, unit tests, and a CI smoke test.

## Repository structure

```text
src/flight_analysis/
  travel_quality.py        # three-source data quality contract
  travel_cleaning.py       # canonical leg, stay, and trip transformations
  travel_analysis.py       # KPIs and decision-focused aggregations
  travel_visualization.py  # charts tied to recommendations
  travel_pipeline.py       # primary end-to-end orchestration
  cli.py                   # primary and legacy commands
tests/                     # unit tests and small synthetic fixtures
docs/                      # dictionary, provenance/license, executive summary
.github/workflows/ci.yml   # unit and CLI smoke test
Capstone_Projek.ipynb      # legacy notebook retained for audit history
```

## Reproduce from a clean environment

Prerequisites: Python 3.11 or 3.12 and the three dataset files in the project root. Raw CSVs and generated outputs are ignored by Git.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.lock
python -m pip install --no-deps -e .
python -m flight_analysis run --flights flights.csv --hotels hotels.csv --users users.csv --output-dir artifacts/travel --clean-output
```

On macOS/Linux, activate with `source .venv/bin/activate`. `--clean-output` deletes only the pipeline's known generated filenames before rebuilding them.

## Outputs

The primary pipeline produces:

- `trip_summary.csv`: one row per round trip;
- cleaned leg and hotel tables;
- JSON data-quality and source-hash manifests;
- KPI, cabin, agency, company, hotel, route, and monthly tables;
- three decision-focused charts;
- an executive summary with a business question, insights, recommendations, limitations, and next decision.

See the [data dictionary](docs/DATA_DICTIONARY.md), [source and license record](docs/DATA_SOURCE_AND_LICENSE.md), and [executive summary](docs/EXECUTIVE_SUMMARY.md).

## Verified dataset baseline

The official package contains 271,888 flight legs, 40,552 hotel stays, and 1,340 users. The pipeline reconciles these into 135,944 round trips. The local quality gate reports no errors for schema, duplicates, required values, numeric ranges, dates, category domains, keys, two-leg route reversal, or hotel-trip alignment.

These are synthetic records. The project demonstrates analytical method and controls; it does not estimate savings for a real company.

## Tests and CI

```powershell
python -m pytest
python -m flight_analysis run --flights tests/fixtures/travel/flights.csv --hotels tests/fixtures/travel/hotels.csv --users tests/fixtures/travel/users.csv --output-dir artifacts/smoke --clean-output
```

CI installs the pinned lock file on Python 3.11, runs all unit tests, and executes the primary CLI against a small committed fixture. It does not require or upload the raw dataset.

## Legacy notebook and source

The unrelated root `flight.csv` and the original notebook remain available only for audit history. Reproduce that earlier listing analysis with:

```powershell
python -m flight_analysis run-legacy --input flight.csv --output-dir artifacts/legacy --clean-output
```

The primary analysis uses `flights.csv`, `hotels.csv`, and `users.csv` from the licensed package; it does not combine them with `flight.csv`.
