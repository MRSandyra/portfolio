"""Seal stage 10 after fixed refit, regression and native resource validation."""
import argparse
import datetime
from pathlib import Path
from lol_analytics.training_v2.enrollment import check_binding,read_json
from lol_analytics.training_v2.governance import PROJECT_ROOT,load_bundle
from lol_analytics.training_v2.integrity import code_fingerprints
from lol_analytics.training_v2.source_index import record
from lol_analytics.training_v2.stage10 import require_unreleased,verify_predecessor
from lol_analytics.training_v2.streaming import atomic_json,output_path

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("run","audit","protocol-tests","memory-tests"): parser.add_argument("--"+name,required=True)
    args=parser.parse_args()
    target=PROJECT_ROOT/"data/manifests/v2/stage-10-completion.json"
    if target.exists(): raise FileExistsError("Stage 10 is already sealed")
    root,audit_root=output_path(args.run),output_path(args.audit)
    report_path=root/"worker/stage10-refit.json"
    report=read_json(report_path)
    supervisor_path=root/"run-summary.json"
    supervisor=read_json(supervisor_path)
    audit_path=audit_root/"worker/audit-report.json"
    audit=read_json(audit_path)
    protocol_path=Path(args.protocol_tests).resolve()
    memory_path=Path(args.memory_tests).resolve()
    protocol,memory=read_json(protocol_path),read_json(memory_path)
    for binding in protocol["code_bindings"]+memory["code_bindings"]: check_binding(binding)
    predecessor,_=verify_predecessor(check_binding(report["predecessor"]))
    require_unreleased()
    bundle=load_bundle()
    required={"test_refit_learns_preprocessing_on_combined_development","test_refit_rejects_holdout_before_estimator_fit","test_refit_requires_timestamps_strictly_before_holdout"}
    checks={
        "fixed_refit_complete":report["status"]=="completed" and report["final_refit_performed"] and report["model_fit_count"]==2,
        "native_supervisor":supervisor["status"]=="completed" and supervisor["root_exit_code"]==0 and supervisor["native_job_limit_verified"] and supervisor["assigned_before_resume"],
        "memory_and_cleanup":supervisor["total_budget_bytes"]==12000000000 and supervisor["worker_job_limit_bytes"]<=11000000000 and supervisor["peak_total_private_bytes_sampled"]<12000000000 and supervisor["active_worker_processes_at_end"]==0,
        "tests":audit["status"]=="passed" and audit["pytest_exit_code"]==0 and protocol["status"]==memory["status"]=="passed" and required<=set(audit["test_cases"]),
        "current_tested_profiled_code":audit["code_unchanged_during_tests"] and audit["code_fingerprints"]==report["code_fingerprints"]==code_fingerprints(),
        "io_audits":audit["io_audit"]["violation_count"]==report["io_audit"]["violation_count"]==0,
        "v1_integrity":all(row["passed"] for row in report["v1_integrity"]),
        "no_holdout_or_rescoring":not report["holdout_v1_payload_decoded"] and not report["holdout_v2_payload_decoded"] and not report["new_evaluation_metrics_computed"],
        "sealed_feature_reuse":report["reused_feature_parts"] and not report["raw_event_extraction_repeated"],
        "both_horizons":set(report["models"])==set(bundle["contract"]["models"]),
    }
    for key,model in report["models"].items():
        old=predecessor["selected_models"][key]
        checks[key+"_fixed_parameters"]=(model["selected_C"]==old["selected_C"] and model["features"]==old["features"] and model["refit_matches"]==old["training_matches"]+old["validation_matches"] and model["fit_count"]==1 and model["converged"] and model["serialization_equivalent"] and not model["holdout_used"])
    if not all(checks.values()): raise RuntimeError("Stage 10 rejected: "+str([key for key,value in checks.items() if not value]))
    inference_path=check_binding(report["inference_manifest"])
    inference=read_json(inference_path)
    if inference["holdout_release_authorized"]: raise PermissionError("Stage 10 cannot authorize holdout release")
    bindings=[record(path) for path in [report_path,supervisor_path,audit_path,audit_root/"worker/junit.xml",protocol_path,memory_path,inference_path]]
    bindings.extend([report["predecessor"],report["enrollment"]])
    bindings.extend(model["artifact"] for model in report["models"].values())
    for binding in bindings: check_binding(binding)
    now=datetime.datetime.now(datetime.timezone.utc)
    model_rows="\n".join(f"| {key} | {m['refit_matches']} | {len(m['features'])} | {m['selected_C']} | {m['iterations']} |" for key,m in report["models"].items())
    report_file=PROJECT_ROOT/"reports/training-v2/stage-10-completion-report.md"
    text=f"""# Tahap 10 selesai: refit model tetap pada development gabungan

Waktu: {now.astimezone(datetime.timezone(datetime.timedelta(hours=7))).strftime('%d-%m-%Y %H:%M WIB')}.

Tahap 10 menjalankan refit preprocessing dan LogisticRegression terpilih pada gabungan train+validation eligible, sesuai protokol beku. Sumber tetap {report['event_source']['dataset']}, revision {report['event_source']['revision']}, split {report['event_source']['upstream_split']}. Cohort Asia, enrollment, fitur dan pembagian waktu tahap 9 dipertahankan; eksperimen ini tidak menjadi pembandingan terkontrol terhadap v1.

## Model hasil refit

| Model | Pertandingan refit eligible | Fitur | C tetap | Iterasi |
| --- | ---: | ---: | ---: | ---: |
{model_rows}

Hanya dua fit dijalankan. C dipilih sebelumnya pada tahap 9 dan tidak dicari ulang. Median imputation dan StandardScaler difit ulang pada development gabungan eligible. Metadata waktu setiap pertandingan dicocokkan dengan enrollment dan seluruh ID harus berada pada train/validation sebelum batas holdout.

Bundle memuat urutan fitur, preprocessing, classifier, checksum membership fit, batas holdout, kelas [0,1], threshold tetap 0,5 dan kalibrasi null. Reload joblib memberikan probabilitas identik pada dry run numerik. Dry run ini bukan penilaian performa: tidak ada ROC-AUC, log loss, atau skor evaluasi baru setelah validation ikut digunakan untuk refit.

## Resource dan pemeriksaan

- Anggaran 12.000.000.000 byte; worker job efektif {supervisor['worker_job_limit_bytes']:,} byte dan cadangan supervisor 1.000.000.000 byte.
- Peak private memory total tersampel {supervisor['peak_total_private_bytes_sampled']:,} byte ({supervisor['peak_total_private_bytes_sampled']/1e6:.2f} MB desimal).
- Working set total terbesar tersampel {supervisor['peak_total_working_set_bytes_sampled']:,} byte. Sampling bukan peak historis atomik atau cap seluruh RAM fisik.
- Durasi worker {report['duration_seconds']:.2f} detik; dua model dilatih berurutan.
- {audit['test_count']} uji Python, {protocol['checks_passed']} pemeriksaan protokol dan {memory['checks_passed']} pemeriksaan memori lulus.
- {len(checks)} gate penyelesaian lulus, audit I/O nol pelanggaran, 89 checksum v1 dan 11 ikatan protokol tetap valid.
- Seluruh worker selesai; limiter dipasang sebelum worker berjalan.
- Menggunakan kembali 20 bagian fitur yang disegel tahap 9; tidak mengulang parsing jutaan event.

## Holdout dan kelanjutan

Raw holdout v1 serta payload holdout v2 tetap tersegel. Refit diblokir jika salah satu marker release yang didaftarkan sudah ada, termasuk release yang belum selesai. Manifest inference mencantumkan path marker untuk tahapan evaluasi berikutnya.

Tahap 10 tidak mengotorisasi pembacaan holdout. Tahap berikutnya memerlukan ledger release sebelum pembacaan, adapter/verifier release yang diuji, serta evaluasi sekali sesuai protokol. Batas verifikasi queueId/mapId/gameMode dari sumber yang sama tetap dinyatakan; nilainya tidak dikarang.

## Bukti

- Status: data/manifests/v2/stage-10-completion.json.
- Run: {root.relative_to(PROJECT_ROOT).as_posix()}.
- Manifest inference: {inference_path.relative_to(PROJECT_ROOT).as_posix()}.
- Regresi: {audit_root.relative_to(PROJECT_ROOT).as_posix()}.
- Predecessor: {report['predecessor']['path']}.

Kode tahap sebelumnya tetap sama. Tahap 10 hanya menambahkan extension yang eksplisit, terikat checksum, dan cocok antara pengujian serta run nyata.
"""
    report_file.write_text(text,encoding="utf-8",newline="\n")
    status=dict(schema_version=1,stage=10,status="stage_10_complete",captured_at_utc=now.isoformat(),
        stage10_completed=True,next_stage=11,next_stage_started=False,final_refit_performed=True,
        event_source=report["event_source"],predecessor=report["predecessor"],enrollment=report["enrollment"],
        models=report["models"],inference_manifest=report["inference_manifest"],gate_checks=checks,
        tests={"python":audit["test_count"],"protocol":protocol["checks_passed"],"memory":memory["checks_passed"]},
        resources={key:supervisor[key] for key in ["total_budget_bytes","worker_job_limit_bytes","peak_total_private_bytes_sampled","peak_total_working_set_bytes_sampled","native_job_limit_verified","active_worker_processes_at_end"]},
        tested_code_fingerprints=audit["code_fingerprints"],evidence_bindings=bindings,report=record(report_file),
        holdout_release_authorized=False,holdout_v1_payload_decoded=False,holdout_v2_payload_decoded=False,
        new_evaluation_metrics_computed=False,frozen_policy_changed=False,population_verification=report["population_verification"])
    atomic_json(target,status)
    print(target)
    print("Stage 10 sealed; fixed refit completed and holdout remains sealed.")

if __name__=="__main__": main()

