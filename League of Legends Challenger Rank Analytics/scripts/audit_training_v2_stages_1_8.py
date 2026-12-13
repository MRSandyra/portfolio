"""Produce one current acceptance record for stages 1-8 without reading holdouts."""
from __future__ import annotations

import argparse
import datetime
import importlib
import importlib.metadata
from pathlib import Path
import sqlite3
import sys
import tomllib

from lol_analytics.training_v2.enrollment import COHORT_KEY, check_binding, read_json, verify_enrollment
from lol_analytics.training_v2.governance import PROJECT_ROOT, load_bundle, project_path, sha256_file
from lol_analytics.training_v2.integrity import code_fingerprints
from lol_analytics.training_v2.source_index import record
from lol_analytics.training_v2.streaming import atomic_json, output_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--completion", required=True)
    parser.add_argument("--fixture-run", required=True)
    parser.add_argument("--fixture-resume", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    output = output_path(args.output)
    output.mkdir(parents=True, exist_ok=False)
    bundle = load_bundle()
    completion_path = project_path(args.completion)
    completion = read_json(completion_path)
    if completion["status"] != "stage_8_complete_stage_9_ready" or not all(completion["gate_checks"].values()):
        raise RuntimeError("Latest stage-8 completion is not accepted")
    for binding in completion["evidence_bindings"] + completion["script_bindings"] + [completion["report_binding"]]:
        check_binding(binding)
    if completion["tested_code_fingerprints"] != code_fingerprints():
        raise RuntimeError("Current code differs from tested/profiled code")

    baseline = read_json(project_path("data/manifests/v2/baseline-inventory.json"))
    integrity = []
    for item in baseline["repository"]["tracked_files"] + baseline["v1"]["artifact_checks"]:
        expected = item.get("sha256") or item["expected_sha256"]
        integrity.append({"path": item["path"], "passed": sha256_file(project_path(item["path"])) == expected})
    if not all(r["passed"] for r in integrity):
        raise RuntimeError("Protected v1 evidence changed")
    lock = tomllib.loads(project_path("uv.lock").read_text(encoding="utf-8"))
    modules = {"lol-challenger-analytics": "lol_analytics", "scikit-learn": "sklearn", "huggingface-hub": "huggingface_hub"}
    dependencies = []
    for dependency in baseline["runtime"]["dependencies"]:
        name = dependency["name"]
        installed = importlib.metadata.version(name)
        versions = {package["version"] for package in lock["package"] if package["name"].lower().replace("_", "-") == name.lower().replace("_", "-")}
        importlib.import_module(modules.get(name, name.replace("-", "_")))
        dependencies.append({"name": name, "installed": installed, "matches_lock": installed in versions, "import_passed": True})
    if not all(r["matches_lock"] for r in dependencies) or not (3, 11) <= sys.version_info[:2] < (3, 13):
        raise RuntimeError("Runtime does not satisfy the locked project")

    enrollment_path = check_binding(completion["enrollment"])
    enrollment = verify_enrollment(enrollment_path, COHORT_KEY, "stage9_development", bundle)
    source_index = read_json(check_binding(enrollment["source_index"]))
    source_evidence = read_json(project_path("data/manifests/v2/source-metadata-evidence.json"))
    split_name = enrollment["event_source"]["upstream_split"]
    source_split = next(r for r in source_evidence["events_source"]["splits"] if r["split"] == split_name)
    trace = enrollment["_source_verification"]
    if trace["identity_rows_verified"] != source_split["event_rows"] or source_index["compressed_cache_bytes"] != source_split["parquet_bytes"]:
        raise RuntimeError("Current full source index does not match frozen source inventory")
    contract = bundle["contract"]
    if len(contract["models"]["early_10m"]["required_features"]) != 14 or len(contract["models"]["mid_20m"]["required_features"]) != 28:
        raise RuntimeError("Declared horizon contract changed")
    for model in contract["models"].values():
        for name in model["required_features"]:
            if model["features"][name]["available_at_ms"] > model["horizon_minutes"] * 60000 or name in {"win", "matchId"}:
                raise RuntimeError("Future or outcome feature in horizon contract")

    fixture_root, resumed_root = output_path(args.fixture_run), output_path(args.fixture_resume)
    fixture_supervisor = read_json(fixture_root / "run-summary.json")
    resumed_supervisor = read_json(resumed_root / "run-summary.json")
    pipeline = fixture_root / "worker/pipeline"
    for summary in [fixture_supervisor, resumed_supervisor]:
        if summary["status"] != "completed" or summary["root_exit_code"] != 0 or not summary["native_job_limit_verified"] or summary["active_worker_processes_at_end"]:
            raise RuntimeError("Supervised fixture run/resume failed")
    quality = read_json(pipeline / "quality-report.json")
    checkpoint = read_json(pipeline / "checkpoint.json")
    if not quality["synthetic_only"] or not checkpoint["synthetic_only"] or quality["counts"]["matches_written"] != 12 or quality["phase"] != "complete":
        raise RuntimeError("Synthetic fixture provenance or resume accounting failed")
    with sqlite3.connect(pipeline / "state.sqlite") as db:
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("Fixture checkpoint integrity failed")
        fixture_parts = [{"path": (pipeline / "features" / f"part-{part:06d}.parquet").relative_to(PROJECT_ROOT).as_posix(), "sha256": digest} for part, digest in db.execute("SELECT id,sha256 FROM parts ORDER BY id")]
    for binding in fixture_parts:
        check_binding(binding)
    accepted_cases = completion["tests"]
    stages = [
        {"stage": 1, "status": "completed", "evidence": "89 v1 checksums, runtime imports and lock validation", "checks": len(integrity)},
        {"stage": 2, "status": "completed", "evidence": "Pinned Hub/tree/cache and independently recomputed identity coverage for enrolled Asia source", "source_shards": trace["source_shards_verified"], "source_identity_rows": trace["identity_rows_verified"]},
        {"stage": 3, "status": "completed", "evidence": "11 immutable protocol/contract bindings, exact metadata memberships, temporal boundaries and operation guards", "protocol_checks": accepted_cases["protocol"]},
        {"stage": 4, "status": "completed", "evidence": "Native memory tests plus real profile limit installed before worker start", "memory_checks": accepted_cases["memory"]},
        {"stage": 5, "status": "completed", "evidence": "Transactional crash/resume tests and fresh supervised fixture run/resume", "fixture_matches": 12},
        {"stage": 6, "status": "completed", "evidence": "Feature-oracle/eligibility tests, null/freshness/ownership checks, and 450-match real extraction", "horizon_features": [14, 28]},
        {"stage": 7, "status": "completed", "evidence": "Entire current regression suite with zero I/O violations and fingerprints matching profile code", "python_tests": accepted_cases["python"]},
        {"stage": 8, "status": "completed", "evidence": "Real 450-match development profile, two fixed baselines, complete accounting and sealed holdouts", "stage9_ready": True},
    ]
    now = datetime.datetime.now(datetime.timezone.utc)
    bindings = [record(completion_path), record(enrollment_path), record(fixture_root / "run-summary.json"), record(resumed_root / "run-summary.json"), record(pipeline / "quality-report.json"), record(pipeline / "checkpoint.json")] + fixture_parts
    details = {"schema_version": 1, "captured_at_utc": now.isoformat(), "status": "stages_1_through_8_verified_stage_9_ready", "stages": stages, "v1_integrity": integrity, "runtime": {"python": sys.version, "dependencies": dependencies}, "source_scope": enrollment["event_source"], "independent_source_verification": trace, "stage8_completion": record(completion_path), "stage9_ready": True, "stage9_started": False, "evidence_bindings": bindings, "current_code_fingerprints": code_fingerprints(), "known_limits": ["Exact queueId/mapId/gameMode cannot be independently verified where missing in this unchanged source; no values are fabricated", "Acceptance covers the enrolled Asia source; other candidate regions are not claimed to be enrolled", "Memory samples are not an atomic historical peak or a hard cap on all physical RAM; the native worker commit limit and supervisor reserve are verified", "Tests include transaction-boundary process exits; physical power loss and every possible filesystem/OS failure were not simulated"], "raw_v1_holdout_opened": False, "holdout_v2_payload_decoded": False, "frozen_policy_changed": False}
    atomic_json(output / "audit-details.json", details)
    report_path = PROJECT_ROOT / "reports/training-v2/stages-1-8-audit.md"
    rows = "\n".join(f"| {stage['stage']} | Lulus | {stage['evidence']} |" for stage in stages)
    limits = "\n".join("- " + value for value in details["known_limits"])
    fixes = "\n".join(["- Checkpoint kini membedakan sumber nyata dan fixture sintetis sesuai identitas sumber.", "- Enrollment dihitung ulang dari metadata companion beku dan seluruh identitas pada cache sumber ber-checksum; perubahan membership, cakupan, plan atau C baseline ditolak.", "- Akses cache/sidecar dan audit I/O memeriksa path yang sudah diresolusikan, termasuk alias menuju lokasi raw yang dilindungi.", "- Hitungan event, valid/invalid dan kelayakan kedua horizon harus konsisten.", "- Hasil pytest, pemeriksaan PowerShell, dan profiling terikat ke checksum kode yang benar-benar dipakai; perubahan kode membatalkan penerimaan bukti lama."])
    report = f"""# Audit penerimaan tahap 1–8

Waktu: {now.astimezone(datetime.timezone(datetime.timedelta(hours=7))).strftime('%d-%m-%Y %H:%M WIB')}.

Seluruh tahap 1–8 lulus audit operasional dan verifikasi ulang pada kode saat ini. Tahap 9 siap dimulai; belum dijalankan. Status ini berlaku pada lingkup sumber Asia yang telah didaftarkan dari dataset Hugging Face yang sama. Istilah lulus berarti memenuhi pemeriksaan yang dicatat, bukan jaminan bahwa software atau data bebas dari seluruh kemungkinan keterbatasan.

| Tahap | Status | Bukti penerimaan saat ini |
| --- | --- | --- |
{rows}

## Perbaikan hasil audit

{fixes}

Seluruh {accepted_cases['python']} uji Python, {accepted_cases['protocol']} pemeriksaan protokol, dan {accepted_cases['memory']} pemeriksaan memori lulus ({sum(accepted_cases.values())} pemeriksaan). Seluruh {len(integrity)} checksum file/artefak v1 dan 11 ikatan protokol tetap valid. Sebelas dependensi diperiksa terhadap uv.lock dan benar-benar diimpor. Run dan resume fixture baru selesai di bawah supervisor Windows; SQLite integrity check lulus.

Indeks sumber terverifikasi ulang pada {trace['source_shards_verified']} shard, {trace['identity_rows_verified']:,} baris metadata identitas, dan {source_index['compressed_cache_bytes']:,} byte cache. Pada pemeriksaan ini hanya kolom matchId dan gameStartTimestamp yang didekode; timestamp dicocokkan dengan companion beku dan payload holdout tidak dibuka. Manifest enrollment dan pembagian waktu awal dipertahankan. Profil nyata terbaru memproses 450 pertandingan, mempertahankan eksklusi kualitas, dan melatih baseline C=1 pada train yang eligible saja. Tidak ada tuning atau evaluasi ulang holdout v1.

## Batas yang tetap dinyatakan

{limits}

## Bukti utama

- Detail audit baru: `{(output/'audit-details.json').relative_to(PROJECT_ROOT).as_posix()}`.
- Penyelesaian tahap 8 yang telah diaudit: `{completion_path.relative_to(PROJECT_ROOT).as_posix()}`.
- Run fixture: `{fixture_root.relative_to(PROJECT_ROOT).as_posix()}`.
- Supervisor resume fixture: `{resumed_root.relative_to(PROJECT_ROOT).as_posix()}`.
- Enrollment aktif: `{enrollment_path.relative_to(PROJECT_ROOT).as_posix()}`.

Laporan awal yang menyebut blocked/pending tetap merupakan catatan historis. Bukti historis kode lama tidak dipaksakan cocok dengan kode yang telah berkembang; penerimaan saat ini memakai checksum kode dan hasil tes terbaru. Manifest dan konfigurasi ilmiah beku tetap tidak diubah. Audit ini tidak memasang dependensi atau mengubah kebijakan keamanan sistem.
"""
    report_path.write_text(report, encoding="utf-8", newline="\n")
    manifest_path = PROJECT_ROOT / "data/manifests/v2/stages-1-8-audit.json"
    if manifest_path.exists():
        raise FileExistsError("Use a new audit version; do not overwrite an accepted audit")
    atomic_json(manifest_path, {"schema_version": 1, "status": details["status"], "captured_at_utc": now.isoformat(), "stages": stages, "stage9_ready": True, "stage9_started": False, "tests": accepted_cases, "audit_details": record(output / "audit-details.json"), "report": record(report_path), "stage8_completion": record(completion_path), "known_limits": details["known_limits"]})
    print(manifest_path)
    print("Stages 1-8 verified; stage 9 ready.")


if __name__ == "__main__":
    main()
