"""Freeze final v2 results from sealed evidence; never decode predictions or fit."""
from __future__ import annotations
import datetime
from pathlib import Path
from .enrollment import check_binding,read_json
from .governance import PROJECT_ROOT,load_bundle
from .integrity import code_fingerprints
from .source_index import record
from .stage11 import verify_predecessor,v1_integrity
from .streaming import atomic_json,output_path


def final_payload(stage11,evaluation,release):
    if (stage11["status"]!="stage_11_complete" or not all(stage11["gate_checks"].values()) or
        release["status"]!="holdout_release_completed" or release["release_count"]!=1 or
        release["post_release_tuning"] or evaluation["model_fit_count"]!=0 or
        evaluation["holdout_v1_payload_decoded"]):
        raise PermissionError("Final freeze requires one completed untuned v2 release")
    return dict(schema_version=1,experiment_id="challenger_training_v2_historical_expansion",
        status="final_holdout_consumed",release_count=1,post_release_tuning=False,
        event_source=evaluation["event_source"],enrollment=evaluation["enrollment"],
        evaluation_scope="historical Asia temporal holdout; not a controlled comparison against v1",
        models=evaluation["models"],paired_horizon_comparison=evaluation["paired_horizon_comparison"],
        bootstrap=evaluation["bootstrap"],population_verification=evaluation["population_verification"],
        holdout_plan=evaluation["holdout_plan"],quality_counts=evaluation["preparation"]["quality"]["counts"],
        cohort_accounting=dict(
            enrolled_holdout=stage11["cohort_accounting"]["enrolled_holdout"],
            coverage_excluded=stage11["cohort_accounting"]["coverage_excluded"],
            processed=stage11["cohort_accounting"]["processed"]),
        new_fit_count=0,predictions_recomputed=False,metrics_recomputed=False,
        uncertainty_scope="conditional on fitted models; no model-refit uncertainty",
        v1_holdout_access=False)


def seal_stage11(run,audit_dir,protocol_file,memory_file):
    root=output_path(run)
    report_path=root/"worker/stage11-evaluation.json"
    report=read_json(report_path)
    started=read_json(check_binding(report["release_started"]))
    canonical=PROJECT_ROOT/"data/manifests/v2"
    if (canonical/"holdout-release-completed.json").exists() or (canonical/"stage-11-completion.json").exists():
        raise PermissionError("Stage 11 already sealed; no rewrite or rescore")
    previous,bundle=verify_predecessor(check_binding(report["predecessor"]))
    supervisor_path=root/"run-summary.json";supervisor=read_json(supervisor_path)
    audit_path=output_path(audit_dir)/"worker/audit-report.json";audit=read_json(audit_path)
    protocol_path,memory_path=Path(protocol_file).resolve(),Path(memory_file).resolve()
    for path in (protocol_path,memory_path):
        output_path(path)
    protocol,memory=read_json(protocol_path),read_json(memory_path)
    for b in protocol["code_bindings"]+memory["code_bindings"]:check_binding(b)
    plan=read_json(check_binding(report["holdout_plan"]))
    required={"test_release_start_is_exclusive_and_blocks_incomplete_retry",
              "test_protected_group_rejected_before_payload",
              "test_stratified_bootstrap_is_deterministic_and_paired",
              "test_post_release_development_admission_is_locked",
              "test_final_freeze_copies_metrics_without_prediction_reads"}
    checks=dict(
        worker_completed=report["status"]=="evaluation_completed_pending_supervisor_seal",
        native_supervisor=supervisor["status"]=="completed" and supervisor["root_exit_code"]==0 and supervisor["native_job_limit_verified"] and supervisor["assigned_before_resume"],
        memory_and_cleanup=supervisor["total_budget_bytes"]==12000000000 and supervisor["worker_job_limit_bytes"]<=11000000000 and supervisor["peak_total_private_bytes_sampled"]<12000000000 and supervisor["active_worker_processes_at_end"]==0,
        regression=audit["status"]=="passed" and audit["pytest_exit_code"]==0 and required<=set(audit["test_cases"]),
        native_tests=protocol["status"]==memory["status"]=="passed",
        tested_code=report["code_fingerprints"]==audit["code_fingerprints"]==code_fingerprints() and audit["code_unchanged_during_tests"],
        io_audits=report["io_audit"]["violation_count"]==audit["io_audit"]["violation_count"]==0,
        v1_integrity=all(r["passed"] for r in report["v1_integrity"]) and all(r["passed"] for r in v1_integrity()),
        one_release=report["release_count"]==started["release_count"]==1 and not started["restart_allowed"],
        zero_fits_no_tuning=report["model_fit_count"]==0 and not report["post_release_tuning"],
        unchanged_source=report["enrollment"]==previous["enrollment"] and report["event_source"]==previous["event_source"],
        payload_scope=not report["holdout_v1_payload_decoded"] and report["holdout_v2_payload_decoded"],
        complete_coverage=report["preparation"]["selected_event_rows"]==sum(plan["expected_rows"].values()) and report["preparation"]["quality"]["counts"]["matches_written"]==len(plan["ids"]),
        preregistered_bootstrap=report["bootstrap"]==bundle["protocol"]["evaluation"]["bootstrap"],
        paired_same_ids=report["paired_horizon_comparison"]["matches"]==report["models"]["mid_20m"]["eligible_matches"])
    for k,m in report["models"].items():
        checks[k+"_fixed_inference"]=(m["fit_count"]==0 and m["predict_proba_calls"]==1 and m["artifact"]==previous["models"][k]["artifact"] and m["selected_C"]==previous["models"][k]["selected_C"] and m["features"]==previous["models"][k]["features"] and m["decision_threshold"]==0.5 and m["calibration"] is None and m["eligible_matches"]>=50)
    if not all(checks.values()):raise RuntimeError("Stage 11 rejected: "+str([k for k,v in checks.items() if not v]))
    if started["holdout_plan"]!=report["holdout_plan"] or started["audit"]!=record(audit_path) or started["code_fingerprints"]!=code_fingerprints():
        raise ValueError("Release start ledger is not bound to completed evaluation")
    bindings=[record(p) for p in (report_path,supervisor_path,audit_path,audit_path.parent/"junit.xml",protocol_path,memory_path,
        root/"worker/pipeline/checkpoint.json",root/"worker/pipeline/quality-report.json",root/"worker/pipeline/state.sqlite")]
    bindings += [report["predecessor"],report["enrollment"],report["release_started"],report["holdout_plan"],started["code_transition"]]
    bindings += report["preparation"]["feature_parts"]
    for m in report["models"].values():bindings += [m["artifact"],m["predictions"]]
    for b in bindings:check_binding(b)
    table="\n".join(f"| {k} | {m['eligible_matches']} | {m['metrics']['roc_auc']:.6f} | [{m['intervals']['roc_auc']['lower']:.6f}, {m['intervals']['roc_auc']['upper']:.6f}] | {m['metrics']['log_loss']:.6f} |" for k,m in report["models"].items())
    report_file=PROJECT_ROOT/"reports/training-v2/stage-11-completion-report.md"
    report_file.write_text(f"""# Tahap 11 selesai: evaluasi holdout v2 sekali
Sumber, revision dan cohort Asia tetap sama dengan tahap 9–10. Tidak ada pertandingan ditambahkan atau training baru.

| Model | Eligible holdout | ROC-AUC | CI 95% | Log loss |
| --- | ---: | ---: | --- | ---: |
{table}

Holdout metadata terdaftar {plan['enrolled_holdout_matches']}; {len(plan['coverage_excluded_ids'])} dikecualikan karena cakupan lengkap berbagi blok dengan identitas terlindungi. Sebanyak {len(plan['ids'])} diproses dengan seluruh kemunculan event pada source pin yang sama. Pengecualian cakupan ditentukan dari metadata identitas sebelum payload dibaca. Quality/eligibility tetap memakai extractor beku. Rincian alasan ada di quality-report.json.

Release dimulai melalui ledger eksklusif sebelum pembacaan payload. Hanya dua panggilan predict_proba (satu per model); nol fit, nol tuning, kalibrasi tetap null dan threshold 0,5. Bootstrap prediksi terstratifikasi 2.000 iterasi, seed 42, CI persentil 95%, berurutan, tanpa refit. Interval bersyarat pada model terlatih.

Peak total private memory tersampel {supervisor['peak_total_private_bytes_sampled']/1e6:.2f} MB, dalam anggaran 12 GB. {audit['test_count']} uji Python, {protocol['checks_passed']} uji protokol dan {memory['checks_passed']} uji memori lulus; {len(checks)} gate lulus. Native limiter terpasang sebelum worker berjalan, seluruh worker selesai. Audit I/O nol pelanggaran dan checksum v1 tetap valid.

Perbandingan horizon sekunder memakai ID yang sama yang eligible pada 20 menit. Hasil Asia ini tidak membuktikan peningkatan terkontrol terhadap v1 Americas/holdout Europe. queueId/mapId/gameMode belum tersedia untuk verifikasi per pertandingan; tidak diisi nilai rekaan. Populasi berasal dari pertandingan yang diidentifikasi lewat pemain Challenger, bukan jaminan semua peserta Challenger.

Payload holdout v1 tidak dibaca. Payload v2 telah digunakan sekali dan dikunci; pengulangan release maupun training real melalui admission ditolak, termasuk setelah release tidak lengkap. Pemulihan sealing hanya memakai laporan evaluasi/checksum yang telah selesai, tanpa inference atau pembacaan payload ulang.
""",encoding="utf-8",newline="\n")
    completion=dict(schema_version=1,stage=11,status="stage_11_complete",stage11_completed=True,
        captured_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        predecessor=report["predecessor"],enrollment=report["enrollment"],event_source=report["event_source"],
        release_started=report["release_started"],evaluation=record(report_path),models=report["models"],
        paired_horizon_comparison=report["paired_horizon_comparison"],gate_checks=checks,
        tests=dict(python=audit["test_count"],protocol=protocol["checks_passed"],memory=memory["checks_passed"]),
        resources={k:supervisor[k] for k in ("total_budget_bytes","worker_job_limit_bytes","peak_total_private_bytes_sampled","peak_total_working_set_bytes_sampled","native_job_limit_verified","active_worker_processes_at_end")},
        tested_code_fingerprints=code_fingerprints(),evidence_bindings=bindings,report=record(report_file),
        cohort_accounting=dict(enrolled_holdout=plan["enrolled_holdout_matches"],coverage_excluded=len(plan["coverage_excluded_ids"]),processed=len(plan["ids"])),
        release_count=1,post_release_tuning=False,holdout_v1_payload_decoded=False,holdout_v2_payload_decoded=True)
    target=canonical/"stage-11-completion.json";atomic_json(target,completion)
    # Last write in the release transaction, after worker, native supervisor and all gates.
    ledger=dict(schema_version=1,status="holdout_release_completed",release_count=1,post_release_tuning=False,
        release_started=report["release_started"],stage11_completion=record(target),
        evaluation=record(report_path),completed_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        code_fingerprints=code_fingerprints())
    with (canonical/"holdout-release-completed.json").open("x",encoding="utf-8",newline="\n") as stream:
        import os
        from .streaming import canonical_json
        stream.write(canonical_json(ledger)+"\n");stream.flush();os.fsync(stream.fileno())
    return completion,report,ledger


def freeze_stage12(directory):
    output=output_path(directory);output.mkdir(parents=True,exist_ok=True)
    canonical=PROJECT_ROOT/"data/manifests/v2"
    stage11_path=canonical/"stage-11-completion.json"
    release_path=canonical/"holdout-release-completed.json"
    stage11,release=read_json(stage11_path),read_json(release_path)
    if release["stage11_completion"]!=record(stage11_path):
        raise ValueError("Release ledger does not bind the stage-11 completion")
    for b in stage11["evidence_bindings"]+[stage11["report"]]:check_binding(b)
    evaluation=read_json(check_binding(stage11["evaluation"]))
    if release["evaluation"]!=stage11["evaluation"] or release["release_started"]!=stage11["release_started"]:
        raise ValueError("Release completion graph differs")
    if code_fingerprints()!=stage11["tested_code_fingerprints"]:
        raise ValueError("Code changed after evaluated release")
    verify_predecessor(check_binding(stage11["predecessor"]));load_bundle();v1_integrity()
    final=final_payload(stage11,evaluation,release)
    final.update(stage11_completion=record(stage11_path),release_completed=record(release_path),
                 captured_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    final_path=canonical/"final-results-v2.json"
    if final_path.exists():raise FileExistsError("Final v2 results are immutable")
    atomic_json(final_path,final)
    paired=final["paired_horizon_comparison"]
    report_path=PROJECT_ROOT/"reports/training-v2/stage-12-final-report.md"
    metric_rows=[]
    for k,m in final["models"].items():
        for metric,value in m["metrics"].items():
            ci=m["intervals"][metric]
            metric_rows.append(f"| {k} | {m['eligible_matches']} | {metric} | {value:.6f} | [{ci['lower']:.6f}, {ci['upper']:.6f}] |")
    diff=paired["differences"]["roc_auc"]
    report_path.write_text(f"""# Hasil akhir training v2 — tahap 12
Status final_holdout_consumed, release_count 1. Model, hyperparameter, preprocessing, fitur, threshold dan kalibrasi sudah dibekukan sebelum release. Dataset tidak ditambah: source {final['event_source']['dataset']}, revision {final['event_source']['revision']}, split {final['event_source']['upstream_split']}; enrollment sama dengan tahap 9 dan 10.

| Model | Eligible holdout | Metrik | Estimasi | CI 95% |
| --- | ---: | --- | ---: | --- |
{chr(10).join(metric_rows)}

10 menit memakai seluruh holdout yang eligible pada 10 menit sebagai estimasi utama. 20 menit memakai seluruh holdout yang eligible pada 20 menit. Perbandingan sekunder pada {paired['matches']} ID identik yang mencapai 20 menit: delta ROC-AUC 20m−10m = {diff['estimate']:.6f}, CI 95% [{diff['lower']:.6f}, {diff['upper']:.6f}]. Ini tidak menggantikan estimasi utama 10 menit.

Bootstrap terstratifikasi berdasarkan label, 2.000 iterasi dengan seed 42 dan interval persentil 95%; pasangan menggunakan indeks resampling yang sama. Interval hanya mencakup variasi sampel prediksi dengan model tetap, bukan ketidakpastian akibat refit. ECE memakai 10 bin probabilitas lebar sama; accuracy memakai threshold 0,5; probabilitas tidak dikalibrasi.

## Akuntansi data
{final['cohort_accounting']['enrolled_holdout']} pertandingan holdout didaftarkan sejak enrollment. {final['cohort_accounting']['coverage_excluded']} dikecualikan berdasarkan indeks identitas karena sumber lengkap memerlukan pembacaan blok yang mengandung ID v1/tidak terdaftar; {final['cohort_accounting']['processed']} pertandingan diproses. Quality counts: {final['quality_counts']}. Jumlah eligible berbeda dari jumlah terdaftar karena cakupan, kualitas pertandingan dan durasi/snapshot minimum. Tidak ada penambahan pertandingan atau perubahan split.

## Batas interpretasi
Evaluasi ini merupakan holdout temporal historis Asia dari sumber Challenger; populasi dapat bercampur tier. queueId/mapId/gameMode belum tersedia untuk verifikasi independen per pertandingan. V1 dilatih pada Americas dan dievaluasi pada holdout Europe dengan rancangan berbeda. Angka v2 tidak boleh dipakai sebagai klaim peningkatan adil terhadap v1 atau sebagai bukti generalisasi lintas wilayah/periode lain.

## Reproduksibilitas dan penguncian
Ledger started ditulis sebelum payload, ledger completed ditulis setelah evaluasi dan pemeriksaan supervisor lulus. Bundle stage 10 tidak berubah. Training real dan release ulang dikunci, termasuk saat ledger started belum completed. Tahap 12 menyalin metrik, interval dan checksum dari evidence stage 11; tidak membaca tabel prediksi, tidak menjalankan inference, tidak menghitung ulang metrik dan tidak melakukan fit. V1 tetap utuh dan holdout v1 tidak dibaca. Status lama sengaja tidak ditulis ulang.

Bukti utama: data/manifests/v2/final-results-v2.json, stage-11-completion.json, holdout-release-started.json, holdout-release-completed.json dan stage-12-completion.json. Pemeriksaan serta memori tahap 11 dicatat pada laporan tahap 11; tahap 12 berjalan sebagai worker pembekuan artefak di bawah supervisor native yang sama dengan anggaran 12 GB. Ringkasan resource tahap 12 diikat pada completion setelah worker berakhir.
""",encoding="utf-8",newline="\n")
    evidence=dict(status="stage12_artifacts_frozen_pending_supervisor",final_results=record(final_path),
        report=record(report_path),stage11_completion=record(stage11_path),release_completed=record(release_path),
        tested_code_fingerprints=code_fingerprints(),new_fit_count=0,predictions_recomputed=False,
        metrics_recomputed=False,raw_payloads_decoded=False)
    atomic_json(output/"stage12-freeze-evidence.json",evidence)
    return evidence


def seal_supervisor(directory):
    root=output_path(directory)
    summary_path=root/"run-summary.json";summary=read_json(summary_path)
    evidence_path=root/"worker/stage12-freeze-evidence.json";evidence=read_json(evidence_path)
    target=PROJECT_ROOT/"data/manifests/v2/stage-12-completion.json"
    if target.exists():raise FileExistsError("Stage 12 is already sealed")
    for name in ("final_results","report","stage11_completion","release_completed"):check_binding(evidence[name])
    checks=dict(artifacts_frozen=evidence["status"]=="stage12_artifacts_frozen_pending_supervisor",
        native_supervisor=summary["purpose"]=="frozen_artifact_report" and summary["status"]=="completed" and summary["root_exit_code"]==0 and summary["native_job_limit_verified"] and summary["assigned_before_resume"],
        memory_and_cleanup=summary["total_budget_bytes"]==12000000000 and summary["worker_job_limit_bytes"]<=11000000000 and summary["peak_total_private_bytes_sampled"]<12000000000 and summary["active_worker_processes_at_end"]==0,
        unchanged_code=evidence["tested_code_fingerprints"]==code_fingerprints(),
        no_rescore_or_fit=not evidence["predictions_recomputed"] and not evidence["metrics_recomputed"] and not evidence["raw_payloads_decoded"] and evidence["new_fit_count"]==0)
    if not all(checks.values()):raise RuntimeError("Stage 12 supervisor gates failed")
    stage11=read_json(check_binding(evidence["stage11_completion"]))
    result=dict(schema_version=1,stage=12,status="stage_12_complete",stage12_completed=True,
        final_state="final_holdout_consumed",release_count=1,post_release_tuning=False,
        final_results=evidence["final_results"],report=evidence["report"],predecessor=evidence["stage11_completion"],
        gate_checks=checks,tests=stage11["tests"],tested_code_fingerprints=code_fingerprints(),
        evidence_bindings=[record(summary_path),record(evidence_path),evidence["release_completed"],evidence["final_results"],evidence["report"]],
        resources={k:summary[k] for k in ("total_budget_bytes","worker_job_limit_bytes","peak_total_private_bytes_sampled","peak_total_working_set_bytes_sampled","native_job_limit_verified","active_worker_processes_at_end")},
        predictions_recomputed=False,metrics_recomputed=False,new_fit_count=0,raw_payloads_decoded=False,
        captured_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    atomic_json(target,result)
    return result
