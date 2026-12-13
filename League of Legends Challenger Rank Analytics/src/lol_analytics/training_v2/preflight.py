"""Stage 8 readiness: metadata access is distinct from real-event admission."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import urllib.request
from typing import Any, Callable

from .governance import PROJECT_ROOT, load_bundle
from .streaming import atomic_json, output_path


def probe_metadata(dataset: str, revision: str, *, opener: Callable[..., Any] | None = None) -> dict[str, Any]:
    # This function only requests repository metadata, never rows, labels, or shards.
    url = f"https://huggingface.co/api/datasets/{dataset}/revision/{revision}"
    try:
        with (opener or urllib.request.urlopen)(url, timeout=10) as response:
            payload = response.read(2 * 1024 * 1024 + 1)
        if len(payload) > 2 * 1024 * 1024:
            raise ValueError("Metadata response exceeds bounded size")
        data = json.loads(payload)
        if data.get("sha") != revision:
            raise ValueError("Metadata revision differs from the frozen source candidate")
        return dict(status="passed", endpoint=url, revision=revision, event_data_requested=False)
    except Exception as exc:
        return dict(status="blocked", endpoint=url, error_type=type(exc).__name__, error=str(exc), event_data_requested=False)


def run_preflight(directory: str | Path, *, probe: bool = True, opener: Callable[..., Any] | None = None, enrollment_path: str | Path | None = None) -> dict[str, Any]:
    bundle = load_bundle()
    output = output_path(directory)
    if output.exists():
        raise FileExistsError("Stage 8 preflight requires a fresh output directory")
    output.mkdir(parents=True)
    source = next(item for item in bundle["admission"]["candidate_sources"] if item["role"] == "metadata_index_candidate_only")
    network = probe_metadata(source["dataset"], source["revision"], opener=opener) if probe else dict(status="not_tested", event_data_requested=False)
    blockers = []
    enrollment = None
    if enrollment_path is not None:
        try:
            from .enrollment import COHORT_KEY, verify_enrollment
            from .stage8 import materialize_profile
            enrollment = verify_enrollment(enrollment_path, COHORT_KEY, "profile_development", bundle)
        except Exception as exc:
            blockers.append("Separate enrollment verification failed: " + str(exc))
    else:
        blockers.extend([
            "No exact real match-ID allowlist and cohort membership enrolled",
            "Frozen policy does not authorize real event parsing without separate enrollment",
            "No verified real-source enrollment supplied to the integrated adapter",
        ])
    if network["status"] != "passed":
        blockers.append("Worker HTTPS metadata access is not verified")
    result = dict(
        schema_version=1,stage=8,status="blocked" if blockers else "ready_for_profiling",profiling_performed=False,
        planned_development_matches_min=200,planned_development_matches_max=500,
        actual_real_matches_processed=0,actual_real_training_performed=False,
        enrolled_real_cohorts=1 if enrollment else 0,
        source_candidate=source,metadata_network_probe=network,blockers=blockers,
        disk_free_bytes=shutil.disk_usage(PROJECT_ROOT).free,
        source_event_open_attempted=False,holdout_opened=False,training_ready=not blockers,
        training_scope="registered development profile baseline only",
        separate_enrollment=str(enrollment_path) if enrollment_path is not None else None,
        frozen_policy_changed=False,
        required_before_profiling=[
            "Worker HTTPS access", "Exact source allowlist disjoint from all excluded v1 IDs",
            "Immutable new enrollment manifest and metadata-only temporal memberships",
            "Tested real-source verifier/adapter and Windows limited worker",
        ],
    )
    atomic_json(output / "preflight.json", result)
    return result
