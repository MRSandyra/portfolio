"""Command-line interface for the primary travel and legacy offer analyses."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from flight_analysis.pipeline import run_pipeline
from flight_analysis.travel_pipeline import run_travel_pipeline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Analyze the licensed synthetic corporate-travel dataset reproducibly."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    run = subparsers.add_parser(
        "run", help="Run the primary three-source travel analysis."
    )
    run.add_argument("--flights", type=Path, required=True)
    run.add_argument("--hotels", type=Path, required=True)
    run.add_argument("--users", type=Path, required=True)
    run.add_argument("--output-dir", type=Path, default=Path("artifacts/travel"))
    run.add_argument(
        "--clean-output",
        action="store_true",
        help="Remove only known generated files before rebuilding them.",
    )
    legacy = subparsers.add_parser(
        "run-legacy", help="Run the retained single-file flight-offer audit."
    )
    legacy.add_argument("--input", type=Path, required=True)
    legacy.add_argument("--output-dir", type=Path, default=Path("artifacts/legacy"))
    legacy.add_argument("--clean-output", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "run":
        try:
            result = run_travel_pipeline(
                args.flights,
                args.hotels,
                args.users,
                args.output_dir,
                args.clean_output,
            )
        except (FileNotFoundError, ValueError) as exc:
            print(f"ERROR: {exc}")
            return 2
        print(json.dumps(result, indent=2))
        return 0
    if args.command == "run-legacy":
        try:
            result = run_pipeline(args.input, args.output_dir, args.clean_output)
        except (FileNotFoundError, ValueError) as exc:
            print(f"ERROR: {exc}")
            return 2
        print(json.dumps(result, indent=2))
        return 0
    return 2
