"""Synthetic preparation entry point; never a model-training command."""

from __future__ import annotations

import argparse
import json

from .governance import FIXTURE_KEY, PROJECT_ROOT
from .streaming import run_pipeline


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--batch-size", type=int, default=5000)
    parser.add_argument("--part-matches", type=int, default=256)
    parser.add_argument("--control")
    args = parser.parse_args()
    result = run_pipeline(
        PROJECT_ROOT / "data/sample/events.jsonl", args.output, cohort_key=FIXTURE_KEY,
        resume=args.resume, batch_size=args.batch_size, part_matches=args.part_matches,
        control_path=args.control,
    )
    print(json.dumps({key: result[key] for key in ("status", "phase", "counts", "synthetic_only")}, indent=2))


if __name__ == "__main__":
    main()
