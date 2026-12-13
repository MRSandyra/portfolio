"""No real events are fetched by this preflight."""
import argparse
import json
from lol_analytics.training_v2.preflight import run_preflight

if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",required=True)
    parser.add_argument("--enrollment")
    args=parser.parse_args()
    result=run_preflight(args.output,enrollment_path=args.enrollment)
    print(json.dumps({key:result[key] for key in ("status","profiling_performed","actual_real_matches_processed","blockers","metadata_network_probe")},indent=2))
