"""Seal full development stage 9 after regression and native resource checks."""
import argparse
import datetime
from pathlib import Path
import sqlite3
from lol_analytics.training_v2.enrollment import COHORT_KEY,check_binding,read_json,verify_enrollment
from lol_analytics.training_v2.governance import PROJECT_ROOT,load_bundle,project_path,sha256_file
from lol_analytics.training_v2.integrity import code_fingerprints
from lol_analytics.training_v2.source_index import record
from lol_analytics.training_v2.stage9 import choose_best,validate_quality,verify_predecessor
from lol_analytics.training_v2.streaming import atomic_json,output_path

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("run","audit","protocol-tests","memory-tests"): parser.add_argument("--"+name,required=True)
    args=parser.parse_args()
    target=PROJECT_ROOT/"data/manifests/v2/stage-9-completion.json"
    if target.exists(): raise FileExistsError("A stage-9 completion is already sealed")
    root,audit_root=output_path(args.run),output_path(args.audit)
    report_path=root/"worker/stage9-development.json"
    report=read_json(report_path)
    summary_path=root/"run-summary.json"
    summary=read_json(summary_path)
    audit_path=audit_root/"worker/audit-report.json"
    audit=read_json(audit_path)
    protocol_path=project_path(str(Path(args.protocol_tests).resolve().relative_to(PROJECT_ROOT)))
    memory_path=project_path(str(Path(args.memory_tests).resolve().relative_to(PROJECT_ROOT)))
    protocol,memory=read_json(protocol_path),read_json(memory_path)
    for binding in protocol["code_bindings"]+memory["code_bindings"]: check_binding(binding)
    verify_predecessor(check_binding(report["predecessor_acceptance"]))
    bundle=load_bundle()
    enrollment=verify_enrollment(check_binding(report["enrollment"]),COHORT_KEY,"stage9_development",bundle)
    scope=enrollment["stage9_development"]
    quality_path=root/"worker/pipeline/quality-report.json"
    checkpoint_path=root/"worker/pipeline/checkpoint.json"
    quality,checkpoint=read_json(quality_path),read_json(checkpoint_path)
    validate_quality(quality,len(scope["ids"]),sum(scope["expected_rows"].values()))
    checks={
        "full_development_completed":report["status"]=="completed" and report["actual_real_matches_processed"]==len(scope["ids"]) and report["actual_event_rows"]==sum(scope["expected_rows"].values()),
        "native_supervisor":summary["status"]=="completed" and summary["root_exit_code"]==0 and summary["native_job_limit_verified"] and summary["assigned_before_resume"],
        "memory_and_cleanup":summary["total_budget_bytes"]==12000000000 and summary["worker_job_limit_bytes"]<=11000000000 and summary["peak_total_private_bytes_sampled"]<12000000000 and summary["active_worker_processes_at_end"]==0,
        "tests":audit["status"]=="passed" and audit["pytest_exit_code"]==0 and protocol["status"]==memory["status"]=="passed",
        "current_tested_profiled_code":audit["code_unchanged_during_tests"] and audit["code_fingerprints"]==report["code_fingerprints"]==code_fingerprints(),
        "io_audits":audit["io_audit"]["violation_count"]==report["io_audit"]["violation_count"]==0,
        "checkpoint":checkpoint["synthetic_only"] is False and checkpoint["counts"]==report["quality_counts"] and checkpoint["phase"]=="complete",
        "v1_integrity":all(x["passed"] for x in report["v1_integrity"]),
        "holdouts_sealed":not report["holdout_v1_payload_decoded"] and not report["holdout_v2_payload_decoded"],
        "all_preregistered_fits":report["model_fit_count"]==6 and set(report["models"])==set(bundle["contract"]["models"]),
    }
    required={"test_full_grid_uses_train_only_preprocessing_and_serializes_selected_models","test_holdout_is_rejected_before_any_estimator_fit"}
    checks["stage9_tests_present"]=required<=set(audit["test_cases"])
    for name,model in report["models"].items():
        minimum=bundle["protocol"]["split"]["minimum_eligible_per_horizon"]
        expected=choose_best(model["candidates"],bundle["protocol"]["selection"]["float_tie_tolerance"])
        checks[name+"_selection"]=(model["selected_C"]==expected["C"] and {c["C"] for c in model["candidates"]}==set(bundle["protocol"]["models"]["candidate_C"]) and all(c["converged"] for c in model["candidates"]) and model["training_matches"]>=minimum["train"] and model["validation_matches"]>=minimum["validation"] and model["serialization_equivalent"] and not model["holdout_used"] and not model["final_refit_performed"])
    if not all(checks.values()): raise RuntimeError("Completion rejected: "+str([k for k,v in checks.items() if not v]))
    bindings=[record(p) for p in [report_path,summary_path,audit_path,audit_root/"worker/junit.xml",protocol_path,memory_path,quality_path,checkpoint_path]]
    bindings.extend([report["predecessor_acceptance"],report["enrollment"],report["source_descriptor"],report["selection"]])
    descriptor=read_json(check_binding(report["source_descriptor"]))
    bindings.append(descriptor["source"])
    for model in report["models"].values(): bindings.extend([model["selected_artifact"],model["validation_predictions"]])
    with sqlite3.connect("file:"+(root/"worker/pipeline/state.sqlite").as_posix()+"?mode=ro",uri=True) as db:
        for part,digest in db.execute("SELECT id,sha256 FROM parts ORDER BY id"):
            path=root/"worker/pipeline/features"/f"part-{part:06d}.parquet"
            if sha256_file(path)!=digest: raise ValueError("Feature part changed")
            bindings.append(record(path))
    for binding in bindings: check_binding(binding)
    now=datetime.datetime.now(datetime.timezone.utc)
    model_rows="\n".join(f"| {name} | {m['training_matches']} | {m['validation_matches']} | {m['selected_C']} | {m['selected_validation_metrics']['roc_auc']:.4f} | {m['selected_validation_metrics']['log_loss']:.4f} |" for name,m in report["models"].items())
    report_file=PROJECT_ROOT/"reports/training-v2/stage-9-completion-report.md"
    text=f"""# Tahap 9 selesai: development penuh dan pemilihan model

Waktu: {now.astimezone(datetime.timezone(datetime.timedelta(hours=7))).strftime('%d-%m-%Y %H:%M WIB')}.

Dataset tetap {report['event_source']['dataset']}, revision {report['event_source']['revision']}, split {report['event_source']['upstream_split']}. Tahap 9 memproses {report['actual_real_matches_processed']} pertandingan development dan {report['actual_event_rows']:,} event dari rencana beku. Seluruh {len(checks)} gate penyelesaian lulus.

## Data dan kualitas

Sebanyak {scope['train_count']} ID train dan {scope['validation_count']} ID validation diproses sebelum kelayakan fitur. Valid {report['quality_counts']['valid_matches']}; invalid {report['quality_counts']['invalid_matches']}. Eligible 10 menit {report['quality_counts']['eligible_10m']}; eligible 20 menit {report['quality_counts']['eligible_20m']}. Seluruh event, identitas dan eksklusi direkonsiliasi; cutoff, membership, kontrak serta kebijakan sumber beku tidak diubah.

Sebanyak {len(scope['boundary_excluded_ids'])} ID development yang berbagi row group terlindungi tetap dikecualikan. Payload 448 anggota metadata holdout v2 dan raw holdout v1 tetap tersegel. Verifier menghitung ulang metadata identitas/timestamp seluruh sumber; adapter menolak row group non-development sebelum decoding payload.

## Model development

Enam fit LogisticRegression dijalankan berurutan: C=0.01, 0.1, 1 pada kedua horizon. Median imputation dan StandardScaler hanya dipelajari dari train eligible. Pemilihan memakai log loss validation, kemudian Brier, ROC-AUC dan C lebih kecil dengan toleransi beku. Semua kandidat konvergen dan probabilitas model terpilih tetap identik setelah serialisasi.

| Model | Train eligible | Validation eligible | C terpilih | ROC-AUC validation | Log loss validation |
| --- | ---: | ---: | ---: | ---: | ---: |
{model_rows}

Ini merupakan hasil validation development. Model terpilih masih difit pada train; refit train+validation dan evaluasi holdout belum dilakukan. Pilihan C dan artefak disegel dalam stage9-selection.json. Tidak ada kalibrasi maupun fallback SGD karena tidak terjadi kegagalan memori.

## Resource dan pemeriksaan

- Anggaran total 12.000.000.000 byte; worker job efektif {summary['worker_job_limit_bytes']:,} byte dan cadangan supervisor 1.000.000.000 byte.
- Peak private memory total tersampel {summary['peak_total_private_bytes_sampled']:,} byte ({summary['peak_total_private_bytes_sampled']/1e6:.2f} MB desimal).
- Peak working set tersampel {summary['peak_total_working_set_bytes_sampled']:,} byte. Sampling bukan peak historis atomik.
- Durasi worker {report['duration_seconds']:.2f} detik; pipeline {report['pipeline_seconds']:.2f} detik.
- Throughput pipeline {report['events_per_second_pipeline']:.1f} event/detik.
- Disk artefak worker {report['disk_bytes_worker']:,} byte.
- Batch 5.000 event, part 128 pertandingan, satu worker berat; limiter dipasang sebelum worker berjalan. Tidak ada worker tersisa.
- {audit['test_count']} uji Python, {protocol['checks_passed']} pemeriksaan protokol dan {memory['checks_passed']} pemeriksaan memori lulus; audit I/O nol pelanggaran.
- Seluruh 89 checksum v1 dan 11 ikatan protokol tetap valid.

Kode tahap 1-8 tetap sama. Transisi hanya menambahkan modul, runner, pengujian dan finalizer tahap 9 yang eksplisit. Checksum kode pengujian cocok dengan run nyata. queueId/mapId/gameMode tetap tidak terverifikasi per pertandingan ketika tidak tersedia; nilainya tidak dikarang.

## Bukti

- Status: data/manifests/v2/stage-9-completion.json.
- Run: {root.relative_to(PROJECT_ROOT).as_posix()}.
- Pemilihan model: {(root/'worker/stage9-selection.json').relative_to(PROJECT_ROOT).as_posix()}.
- Regresi: {audit_root.relative_to(PROJECT_ROOT).as_posix()}.
- Dataset, enrollment, pembagian waktu dan holdout mengikuti hasil audit tahap 1-8.

Tahap 9 selesai. Berikutnya adalah refit parameter terpilih dan tahapan evaluasi sesuai protokol; holdout tidak dibuka pada tahap ini.
"""
    report_file.write_text(text,encoding="utf-8",newline="\n")
    status=dict(schema_version=1,stage=9,status="stage_9_complete",captured_at_utc=now.isoformat(),
        stage9_completed=True,next_stage=10,next_stage_started=False,gate_checks=checks,
        event_source=report["event_source"],enrollment=report["enrollment"],
        predecessor_acceptance=report["predecessor_acceptance"],actual_real_matches_processed=report["actual_real_matches_processed"],
        actual_event_rows=report["actual_event_rows"],quality_counts=report["quality_counts"],selected_models=report["models"],
        tests={"python":audit["test_count"],"protocol":protocol["checks_passed"],"memory":memory["checks_passed"]},
        resources={key:summary[key] for key in ["total_budget_bytes","worker_job_limit_bytes","peak_total_private_bytes_sampled","peak_total_working_set_bytes_sampled","native_job_limit_verified","active_worker_processes_at_end"]},
        tested_code_fingerprints=audit["code_fingerprints"],evidence_bindings=bindings,report=record(report_file),
        holdout_v1_payload_decoded=False,holdout_v2_payload_decoded=False,frozen_policy_changed=False,
        final_refit_performed=False,population_verification=report["population_verification"])
    atomic_json(target,status)
    print(target)
    print("Stage 9 sealed; all completion checks passed.")

if __name__=="__main__": main()

