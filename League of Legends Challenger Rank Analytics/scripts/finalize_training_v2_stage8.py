"""Seal stage 8 only after real profiling, tests and native resource checks pass."""
from __future__ import annotations

import argparse
import datetime
from pathlib import Path
import sqlite3

from lol_analytics.training_v2.enrollment import COHORT_KEY, check_binding, read_json, verify_enrollment
from lol_analytics.training_v2.governance import PROJECT_ROOT, implementation_bindings, load_bundle, project_path, sha256_file
from lol_analytics.training_v2.source_index import record
from lol_analytics.training_v2.stage8 import validate_profile_quality
from lol_analytics.training_v2.integrity import code_fingerprints
from lol_analytics.training_v2.streaming import atomic_json, output_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--audit", required=True)
    parser.add_argument("--protocol-tests", required=True)
    parser.add_argument("--memory-tests", required=True)
    parser.add_argument("--completion-output", default="data/manifests/v2/stage-8-completion.json")
    parser.add_argument("--report-output", default="reports/training-v2/stage-8-completion-report.md")
    args = parser.parse_args()
    target = project_path(args.completion_output)
    if not target.is_relative_to((PROJECT_ROOT / "data/manifests/v2").resolve()) or target.suffix != ".json":
        raise PermissionError("Completion manifests must remain under v2 manifests")
    if target.exists():
        raise FileExistsError("A stage-8 completion is already sealed")
    profile_root, audit_root = output_path(args.profile), output_path(args.audit)
    profile_path = profile_root / "worker/stage8-profile.json"
    profile = read_json(profile_path)
    supervisor_path = profile_root / "run-summary.json"
    supervisor = read_json(supervisor_path)
    audit_path = audit_root / "worker/audit-report.json"
    audit = read_json(audit_path)
    protocol_path = project_path(str(Path(args.protocol_tests).resolve().relative_to(PROJECT_ROOT)))
    memory_path = project_path(str(Path(args.memory_tests).resolve().relative_to(PROJECT_ROOT)))
    protocol, memory = read_json(protocol_path), read_json(memory_path)
    for binding in protocol["code_bindings"] + memory["code_bindings"]:
        check_binding(binding)
    bundle = load_bundle()
    enrollment_path = check_binding(profile["enrollment"])
    enrollment = verify_enrollment(enrollment_path, COHORT_KEY, "stage9_development", bundle)
    quality_path = profile_root / "worker/pipeline/quality-report.json"
    quality = read_json(quality_path)
    checkpoint_path = profile_root / "worker/pipeline/checkpoint.json"
    checkpoint = read_json(checkpoint_path)
    validate_profile_quality(quality, len(enrollment["profile"]["ids"]))
    required_tests = {"test_adapter_refuses_holdout_group_before_decoding_payload", "test_baseline_imputation_and_scaling_are_fitted_on_train_only", "test_profile_excludes_invalid_matches_and_requires_complete_accounting"}
    checks = {
        "real_profile_completed": profile["status"] == "completed" and profile["profiling_performed"] and profile["actual_real_matches_processed"] == 450,
        "supervisor_completed": supervisor["status"] == "completed" and supervisor["root_exit_code"] == 0,
        "native_limit_installed_before_worker": supervisor["native_job_limit_verified"] and supervisor["assigned_before_resume"],
        "budget_and_cleanup": supervisor["total_budget_bytes"] == 12000000000 and supervisor["peak_total_private_bytes_sampled"] < supervisor["total_budget_bytes"] and supervisor["sampled_worker_private_within_limit"] and supervisor["active_worker_processes_at_end"] == 0,
        "regression_and_isolation_tests": audit["status"] == "passed" and audit["pytest_exit_code"] == 0 and audit["io_audit"]["violation_count"] == 0 and required_tests <= set(audit["test_cases"]),
        "protocol_tests": protocol["status"] == "passed" and protocol["checks_passed"] >= 16,
        "memory_tests": memory["status"] == "passed" and memory["checks_passed"] >= 49,
        "v1_integrity": all(x["passed"] for x in profile["v1_integrity"]),
        "profile_io_audit": profile["io_audit"]["violation_count"] == 0,
        "holdout_sealed": not profile["holdout_v1_payload_decoded"] and not profile["holdout_v2_payload_decoded"],
        "baseline_train_validation_minimums": all(x["training_matches"] >= 200 and x["validation_matches"] >= 50 and x["C"] == 1 and x["fit_count"] == 1 and not x["holdout_used"] and not x["model_selection_performed"] for x in profile["models"].values()),
        "both_declared_horizons": set(profile["models"]) == set(bundle["contract"]["models"]),
        "stage9_development_available": enrollment["stage9_development"]["train_count"] >= 200 and enrollment["stage9_development"]["validation_count"] >= 50 and not enrollment["stage9_development"]["holdout_labels_authorized"],
        "tested_and_profiled_code_is_current": audit.get("code_unchanged_during_tests") is True and audit.get("code_fingerprints") == profile.get("code_fingerprints") == code_fingerprints(),
        "checkpoint_provenance": checkpoint["synthetic_only"] is False and checkpoint["identity"]["cohort_key"] == COHORT_KEY and checkpoint["counts"] == profile["quality_counts"],
        "independent_source_index_verification": profile["independent_source_verification"]["source_shards_verified"] == len(read_json(check_binding(enrollment["source_index"]))["shard_indexes"]) and not profile["independent_source_verification"]["outcome_columns_decoded"],
    }
    if not all(checks.values()):
        raise RuntimeError("Stage 8 cannot be sealed: " + str([k for k, v in checks.items() if not v]))
    bindings = [record(path) for path in [profile_path, supervisor_path, audit_path, audit_root / "run-summary.json", audit_root / "worker/junit.xml", protocol_path, memory_path, quality_path, profile_root / "worker/preflight/preflight.json", enrollment_path, enrollment_path.with_suffix(".sha256")]]
    bindings.append(record(checkpoint_path))
    descriptor_path = check_binding(profile["source_descriptor"])
    descriptor = read_json(descriptor_path)
    bindings.extend([record(descriptor_path), descriptor["source"], enrollment["source_index"]])
    bindings.extend(x["artifact"] for x in profile["models"].values())
    with sqlite3.connect(profile_root / "worker/pipeline/state.sqlite") as db:
        for part_id, digest, _ in db.execute("SELECT id,sha256,rows FROM parts ORDER BY id"):
            path = profile_root / "worker/pipeline/features" / f"part-{part_id:06d}.parquet"
            binding = record(path)
            if binding["sha256"] != digest:
                raise ValueError("Committed feature part changed")
            bindings.append(binding)
    for binding in bindings:
        check_binding(binding)
    next_plan = {
        "schema_version": 1, "status": "ready", "stage": 9, "execution_started": False,
        "enrollment": record(enrollment_path), "source_scope": "stage9_development",
        "development_matches": len(enrollment["stage9_development"]["ids"]),
        "train_matches_before_feature_eligibility": enrollment["stage9_development"]["train_count"],
        "validation_matches_before_feature_eligibility": enrollment["stage9_development"]["validation_count"],
        "event_rows": sum(enrollment["stage9_development"]["expected_rows"].values()),
        "payload_boundary_exclusions": len(enrollment["stage9_development"]["boundary_excluded_ids"]),
        "holdout_metadata_matches_sealed": enrollment["temporal_split"]["counts"]["holdout"],
        "batch_rows": 5000, "part_matches": 128, "max_parallel_heavy_workers": 1,
        "memory_budget_bytes": 12000000000,
        "adapter_api": "materialize_profile(enrollment_path, directory, control_path, scope='stage9_development')",
        "pipeline_api": "run_pipeline(registered_source, output, cohort_key=COHORT_KEY, source_manifest=descriptor_path, batch_size=5000, part_matches=128)",
        "resource_note": "Keep the measured bounded batches and SQLite cache. Stage-8 memory measurements do not prove the entire later workload will have the same peak.",
    }
    atomic_json(profile_root / "stage9-plan.json", next_plan)
    bindings.append(record(profile_root / "stage9-plan.json"))
    now = datetime.datetime.now(datetime.timezone.utc)
    status = {
        "schema_version": 1, "stage": 8, "status": "stage_8_complete_stage_9_ready", "captured_at_utc": now.isoformat(),
        "stage8_completed": True, "stage9_ready": True, "stage9_started": False,
        "actual_real_matches_processed": 450, "actual_real_training_performed": True,
        "event_source": enrollment["event_source"], "enrollment": record(enrollment_path),
        "cohort_metadata_count": len(enrollment["members"]), "temporal_split": enrollment["temporal_split"],
        "profile_quality_counts": profile["quality_counts"], "baseline_models": profile["models"],
        "phase_timings_seconds": profile["pipeline_phase_seconds"], "source_adapter_seconds": profile["source_adapter_seconds"],
        "profile_worker_seconds": profile["duration_seconds"], "supervisor_seconds": supervisor["duration_seconds"],
        "events_per_second_pipeline": profile["events_per_second_pipeline"], "disk_bytes_worker": profile["disk_bytes_worker"],
        "resources": {k: supervisor[k] for k in ["total_budget_bytes", "worker_job_limit_bytes", "supervisor_reserve_bytes", "kernel_peak_job_memory_bytes", "peak_total_private_bytes_sampled", "peak_total_working_set_bytes_sampled", "native_job_limit_verified", "active_worker_processes_at_end"]},
        "tests": {"python": audit["test_count"], "protocol": protocol["checks_passed"], "memory": memory["checks_passed"]},
        "gate_checks": checks, "evidence_bindings": bindings,
        "implementation": implementation_bindings(),
        "script_bindings": [record(PROJECT_ROOT / name) for name in ["scripts/TrainingV2.Protocol.psm1", "scripts/TrainingV2.Memory.psm1", "scripts/run_training_v2_stage8.ps1", "scripts/stage8_training_v2_worker.ps1", "scripts/preflight_training_v2_stage8.py", "scripts/finalize_training_v2_stage8.py"]],
        "population_verification": enrollment["population_verification"], "raw_v1_holdout_opened": False, "holdout_v2_payload_decoded": False,
        "frozen_policy_changed": False, "v1_integrity_files_verified": len(profile["v1_integrity"]),
        "stage9_plan": record(profile_root / "stage9-plan.json"), "report": project_path(args.report_output).relative_to(PROJECT_ROOT).as_posix(),
        "tested_code_fingerprints": audit["code_fingerprints"],
        "independent_source_verification": profile["independent_source_verification"],
    }
    report_path = PROJECT_ROOT / status["report"]
    if not report_path.resolve().is_relative_to((PROJECT_ROOT / "reports/training-v2").resolve()):
        raise PermissionError("Completion report must remain under v2 reports")
    model_rows = "\n".join(
        f"| {name} | {model['training_matches']} | {model['validation_matches']} | {len(model['features'])} | {model['validation_metrics']['roc_auc']:.4f} | {model['validation_metrics']['log_loss']:.4f} | {model['preprocessing_seconds']:.3f} | {model['fit_seconds']:.3f} |"
        for name, model in profile["models"].items()
    )
    timing_rows = "\n".join(f"| {name} | {seconds:.3f} |" for name, seconds in profile["pipeline_phase_seconds"].items())
    flags = "\n".join(f"- `{item['horizon']}` / `{item['reason']}`: {item['count']}" for item in profile["quality_reason_counts"])
    stamp = now.astimezone(datetime.timezone(datetime.timedelta(hours=7))).strftime("%d-%m-%Y %H:%M WIB")
    report_text = f"""# Tahap 8 selesai; tahap 9 siap dimulai

Waktu: {stamp}.

Profiling 450 pertandingan development nyata selesai menggunakan dataset yang sama, `{enrollment['event_source']['dataset']}`, revision `{enrollment['event_source']['revision']}`, split `{enrollment['event_source']['upstream_split']}`. Seluruh gate penyelesaian lulus. Tahap 9 belum dijalankan.

## Penerimaan sumber dan pemisahan data

Indeks identitas mencakup seluruh 95 shard pada split sumber beku. Objek Parquet terkompresi dicache dan diverifikasi dengan SHA-256 dari Hub pada revision tersebut. Tahap indeks hanya mendekode identitas; payload baru dibaca setelah enrollment. Persiapan cache/indeks terpisah dari pengukuran worker profiling.

Manifest enrollment baru memuat {len(enrollment['members'])} pertandingan: {enrollment['temporal_split']['counts']['train']} train, {enrollment['temporal_split']['counts']['validation']} validation, dan {enrollment['temporal_split']['counts']['holdout']} holdout. Batas validation adalah `{enrollment['temporal_split']['validation_boundary_ms']}` epoch-ms dan batas holdout `{enrollment['temporal_split']['holdout_boundary_ms']}` epoch-ms. Pembagian mengikuti aturan timestamp 70/15/15 beserta perpindahan tie ke partisi berikutnya, sebelum outcome dibaca.

Sebanyak 105 ID diagnostik Asia v1 dikecualikan melalui proyeksi identitas dari artefak lama. Namespace platform memisahkan kandidat dari cohort Americas/Europe diagnostik; waktu seluruh kandidat mendahului interval holdout v1. Ada {enrollment['source_metadata_ids_without_event_coverage']} ID companion tanpa cakupan dalam split event yang diindeks dan {enrollment['event_ids_without_companion_metadata']} ID event tanpa metadata companion; ID tersebut tidak didaftarkan.

Profiling memakai 350 anggota train dan 100 anggota validation. Sebelum payload setiap row group didekode, adapter membaca ulang identitasnya dan memastikan seluruh ID adalah anggota development yang terdaftar. Row group yang berbagi ID dengan holdout atau cohort v1 tidak dipakai. Jumlah baris per ID dicocokkan dengan indeks seluruh split untuk membuktikan cakupan lengkap.

## Hasil profiling nyata

| Ukuran | Nilai |
| --- | ---: |
| Pertandingan diproses | 450 |
| Baris event unik | {profile['profile_event_rows']:,} |
| Pertandingan valid | {profile['quality_counts']['valid_matches']} |
| Pertandingan invalid, dikecualikan | {profile['quality_counts']['invalid_matches']} |
| Eligible pada 10 menit | {profile['quality_counts']['eligible_10m']} |
| Eligible pada 20 menit | {profile['quality_counts']['eligible_20m']} |
| Adapter sumber | {profile['source_adapter_seconds']:.3f} detik |
| Pipeline state dan ekstraksi | {profile['pipeline_seconds']:.3f} detik |
| Seluruh worker profil | {profile['duration_seconds']:.3f} detik |
| Seluruh supervisor | {supervisor['duration_seconds']:.3f} detik |
| Throughput pipeline | {profile['events_per_second_pipeline']:.1f} event/detik |
| Disk artefak worker saat profil selesai | {profile['disk_bytes_worker']:,} byte |

| Fase pipeline | Detik |
| --- | ---: |
{timing_rows}

Pertandingan invalid tetap ditolak menurut extractor beku. Seluruh hitungan valid/invalid, eligible/excluded, dan identitas output direkonsiliasi. Ketidaklayakan pada satu horizon tidak diubah menjadi data pelatihan untuk horizon itu. Run awal berhenti pada gate implementasi yang terlalu ketat karena mensyaratkan nol pertandingan invalid; gate diperbaiki menjadi rekonsiliasi serta eksklusi yang eksplisit, tanpa mengubah aturan extractor atau membuang event setelah GAME_END agar pertandingan tampak valid.

Alasan kualitas dan eksklusi, yang dapat saling tumpang tindih:

{flags}

## Baseline pengukuran resource

Masing-masing horizon menjalankan satu LogisticRegression dengan C=1 yang telah dipilih untuk profiling sebelum evaluasi. Imputer median dan scaler hanya difit pada train profil. Minimum 200 train dan 50 validation eligible serta kedua kelas dipenuhi untuk masing-masing horizon. Tidak ada seleksi hyperparameter, kalibrasi, atau evaluasi holdout. Angka validation berikut merupakan hasil baseline profil, bukan hasil final v2.

| Model | Train | Validation | Fitur | Validation ROC-AUC | Validation log loss | Preprocessing detik | Fit detik |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{model_rows}

## Memori dan verifikasi

Anggaran supervisor dan worker adalah 12.000.000.000 byte; batas commit Job Object worker/proses anak efektif {supervisor['worker_job_limit_bytes']:,} byte setelah page alignment, dengan cadangan supervisor 1.000.000.000 byte. Batas dipasang sebelum worker dijalankan. Peak total private memory yang tersampel adalah {supervisor['peak_total_private_bytes_sampled']:,} byte ({supervisor['peak_total_private_bytes_sampled']/1e6:.2f} MB desimal); peak total working set tersampel {supervisor['peak_total_working_set_bytes_sampled']:,} byte. Sampling bukan peak historis atomik, dan shared pages dapat dihitung berulang pada working set. Tidak ada proses worker tersisa.

Seluruh {audit['test_count']} pengujian Python, {protocol['checks_passed']} pemeriksaan protokol, dan {memory['checks_passed']} pemeriksaan memori lulus, total {audit['test_count']+protocol['checks_passed']+memory['checks_passed']} pemeriksaan. Pengujian baru mencakup penolakan payload holdout sebelum decoding, enrollment berubah, cakupan event yang kurang, rekonsiliasi eksklusi, serta imputer/scaler yang tidak belajar dari validation. Seluruh {len(profile['v1_integrity'])} checksum file/artefak v1 dan 11 ikatan protokol tetap valid. Audit I/O profil dan regresi mencatat nol pelanggaran. Raw holdout v1 dan payload holdout v2 tidak dibuka. Kebijakan beku lama tidak diubah; otorisasi nyata berasal dari manifest enrollment terpisah.

## Handoff tahap 9

Rencana tahap 9 siap untuk {next_plan['development_matches']} pertandingan development ({next_plan['train_matches_before_feature_eligibility']} train dan {next_plan['validation_matches_before_feature_eligibility']} validation sebelum pemeriksaan kelayakan fitur), dengan {next_plan['event_rows']:,} baris event. Sebanyak {next_plan['payload_boundary_exclusions']} anggota development tidak masuk rencana payload karena row group bersama menghalangi pembacaan lengkap tanpa menyentuh identitas yang dilindungi. Alasan ini dibekukan berdasarkan identitas sebelum evaluasi. Sebanyak {next_plan['holdout_metadata_matches_sealed']} anggota metadata holdout tetap tersegel; jumlah eligible holdout belum dievaluasi.

Gunakan batch 5.000 baris, part fitur 128 pertandingan, satu worker berat, dan limiter 12 GB yang sama. Margin memori pada profil tidak memerlukan pembesaran batch. Adapter mendukung scope `stage9_development`, dan pipeline memverifikasi descriptor sumber serta enrollment sebelum membaca payload. Pengukuran ini mendukung kelanjutan ke pembesaran development; penggunaan memori dan kualitas tetap diperiksa pada tahap 9.

Kolom queueId/mapId/gameMode tidak tersedia pada sumber yang diperiksa. Keterbatasan verifikasi populasi tetap dilaporkan; nilainya tidak dikarang dan tidak diklaim terverifikasi per pertandingan. Hasil tetap merupakan ekspansi historis dataset, bukan pengujian prospektif setelah v1.

## Bukti dan pengulangan

- Status penyelesaian: `{target.relative_to(PROJECT_ROOT).as_posix()}`.
- Enrollment aktif: `{enrollment_path.relative_to(PROJECT_ROOT).as_posix()}` dan sidecar SHA-256.
- Profil, supervisor, checkpoint, model baseline, dan resource samples: `{profile_root.relative_to(PROJECT_ROOT).as_posix()}`.
- Rencana tahap 9: `{(profile_root/'stage9-plan.json').relative_to(PROJECT_ROOT).as_posix()}`.
- Regresi: `{audit_root.relative_to(PROJECT_ROOT).as_posix()}`.
- Pemeriksaan protokol: `{protocol_path.relative_to(PROJECT_ROOT).as_posix()}`.
- Pemeriksaan memori: `{memory_path.relative_to(PROJECT_ROOT).as_posix()}`.

Untuk mengulang profil, gunakan output baru:

```powershell
$profileOutput = Join-Path $PWD ('artifacts/training-v2/stage8-'+[guid]::NewGuid().ToString('N'))
& .\\scripts\\run_training_v2_stage8.ps1 -EnrollmentManifest {enrollment_path.relative_to(PROJECT_ROOT).as_posix()} -OutputDirectory $profileOutput
```

Laporan ini menggantikan status terblokir pada laporan percobaan sebelumnya. Bukti historis sebelumnya tetap dipertahankan.
"""
    report_path.write_text(report_text, encoding="utf-8", newline="\n")
    status["report_binding"] = record(report_path)
    atomic_json(target, status)
    print(target)
    print("Stage 8 completed; stage 9 ready. All " + str(len(checks)) + " completion gates passed.")


if __name__ == "__main__":
    main()
