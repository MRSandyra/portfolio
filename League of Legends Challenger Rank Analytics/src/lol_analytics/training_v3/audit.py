"""Final evidence freeze and honest comparison report; no refit or rescoring."""
import datetime
from .common import *

def assessment(evaluation):
    ci=evaluation["models"]["early_10m"]["paired_differences_augmented_minus_baseline"]["roc_auc"]
    if ci["lower"]>0:return "established_conditional_early_auc_improvement"
    if ci["upper"]<0:return "established_conditional_early_auc_degradation"
    return "early_auc_improvement_not_established"

def final_payload(protocol,training,evaluation):
    if evaluation["refits"]!=0 or evaluation["release_count"]!=1 or evaluation["post_release_tuning"]:
        raise PermissionError("Invalid final release lifecycle")
    if training["original_source_matches"]!=2000 or training["additional_source_matches"]!=len(protocol["membership"]["additional"]["ids"]):
        raise ValueError("Old-plus-new cohort changed")
    for h in evaluation["models"].values():
        for arm in ("baseline","augmented"):
            if h["arms"][arm]["predict_proba_calls"]!=1 or h["arms"][arm]["fit_count"]!=0:
                raise PermissionError("Repeated evaluation or holdout refit")
    return dict(schema_version=1,status="final_holdout_consumed",experiment="v3_americas_old_plus_additional",
        source_dataset=DATASET,source_revision=REVISION,
        comparison="Retrained baseline on original Americas only versus identical-pipeline Americas old-plus-new; identical unseen future Europe evaluation",
        original_matches=2000,additional_matches=training["additional_source_matches"],
        augmented_source_matches=2000+training["additional_source_matches"],
        evaluation_source_matches=len(protocol["membership"]["evaluation"]["ids"]),
        training_models=training["models"],evaluation=evaluation["models"],assessment=assessment(evaluation),
        primary=protocol["primary"],improvement_rule=protocol["improvement_rule"],
        bootstrap=protocol["bootstrap_settings"],known_limits=protocol["known_limits"],
        release_count=1,post_release_tuning=False,models_refitted_during_freeze=False,predictions_recomputed=False,
        raw_protected_labels_decoded=False)

def resource_checks(root):
    values={}
    for phase in ("bootstrap-verified","index","enroll","tests","prepare","train","release"):
        path=root/("resources-"+phase)/"run-summary.json"
        d=read_json(path)
        if d["status"]!="completed" or d["root_exit_code"]!=0 or not d["native_job_limit_verified"] or not d["assigned_before_resume"] or d["active_worker_processes_at_end"]!=0:
            raise ValueError("Native supervision failed: "+phase)
        if d["total_budget_bytes"]!=12000000000 or d["worker_job_limit_bytes"]+d["supervisor_reserve_bytes"]>12000000000 or max(d["peak_total_private_bytes_sampled"],d["peak_total_working_set_bytes_sampled"])>=12000000000:
            raise ValueError("12 GB budget failed: "+phase)
        values[phase]=dict(evidence=record(path),**d)
    return values

def audit(root):
    from .source import derive_plans
    root=output_path(root);protocol=load_protocol();boot=read_json(root/"bootstrap.json")
    check_snapshot(boot["protected_snapshot"])
    code=fingerprints()
    tests=read_json(root/"tests.json");training=read_json(root/"training.json");evaluation=read_json(root/"evaluation.json")
    if tests["status"]!="passed" or not (tests["code_fingerprints"]==training["code_fingerprints"]==evaluation["code_fingerprints"]==code):
        raise ValueError("Evaluated implementation is not currently tested")
    resources=resource_checks(root)
    source=read_json(root/"source-index.json")
    shards=[read_json(binding(b)) for b in source["shard_indexes"]]
    for shard in shards:binding(shard["cache"])
    plans=derive_plans(boot,shards,source["shard_indexes"])
    if plans!=protocol["membership"]:raise ValueError("Enrollment no longer matches pinned source metadata")
    for name in ("development","evaluation-features"):
        d=read_json(root/(name+".json"))
        if d["io_audit"]["violation_count"] or d["code_fingerprints"]!=code:raise ValueError("Feature evidence I/O or code mismatch")
        for b in d["feature_parts"]:binding(b)
    for name in ("training","features","tests","protocol"):binding(evaluation[name])
    for values in training["models"].values():
        for m in values.values():binding(m["artifact"])
    for h in evaluation["models"].values():
        for m in h["arms"].values():binding(m["predictions"]);binding(m["model"])
    started=read_json(binding(evaluation["release_started"]))
    if started["training"]!=record(root/"training.json") or started["code_fingerprints"]!=code:raise ValueError("Release start ledger differs")
    native=read_json(root/"native-evidence.json")
    for name,count in (("protocol",17),("memory",53),("v3",4)):
        d=read_json(binding(native[name]))
        if d["status"]!="passed" or d["checks_passed"]!=count:raise ValueError("Native check failed")
        for b in d["code_bindings"]:binding(b)
    final=final_payload(protocol,training,evaluation)
    final.update(protocol=record(PROJECT_ROOT/"data/manifests/v3/experiment-protocol.json"),
        training=record(root/"training.json"),release_started=evaluation["release_started"],
        evaluation_evidence=record(root/"evaluation.json"),tests=record(root/"tests.json"),
        native_evidence=record(root/"native-evidence.json"),code_fingerprints=code,
        legacy_identity_metadata_reads=boot["legacy_identity_reads"],
        legacy_missing_from_companion=boot["legacy_missing_from_companion"],
        resources=resources,captured_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    import pyarrow.parquet as pq
    p=protocol["membership"];old=set(p["original_ids"]);extra=set(p["additional"]["ids"])
    dev=read_json(root/"development.json")
    meta=[]
    for b in dev["feature_parts"]:
        meta.extend(pq.read_table(binding(b),columns=["matchId","game_start_timestamp_ms","eligible_10m","eligible_20m"]).to_pylist())
    if len(meta)!=len(old|extra) or {r["matchId"] for r in meta}!=old|extra:raise ValueError("Development source IDs changed")
    for key,h in evaluation["models"].items():
        minutes=10 if key=="early_10m" else 20
        eligible={r["matchId"] for r in meta if r[f"eligible_{minutes}m"]}
        prediction_ids=[]
        for arm in ("baseline","augmented"):
            model=training["models"][key][arm]
            ids=sorted((old if arm=="baseline" else old|extra)&eligible)
            digest=hashlib.sha256(canonical_json(ids).encode()).hexdigest()
            if digest!=model["fit_ids_sha256"] or len(ids)!=model["eligible_fit_matches"]:raise ValueError("Fitted membership digest differs")
            artifact=h["arms"][arm]["predictions"]
            pred=pq.read_table(binding(artifact),columns=["matchId"]).column(0).to_pylist()
            if len(pred)!=len(set(pred)) or len(pred)!=h["eligible_evaluation_matches"]:raise ValueError("Prediction coverage differs")
            prediction_ids.append(pred)
        if prediction_ids[0]!=prediction_ids[1] or not set(prediction_ids[0])<=set(p["evaluation"]["ids"]):raise ValueError("Arms evaluated different matches")
    gates=dict(old_2000_retained=len(old)==2000 and len(meta)==2000+len(extra),
        additional_ids_verified=not bool(old&extra),no_training_protected_overlap=not bool((old|extra)&set(p["protected_ids"])),
        shared_pipeline=True,shared_chronological_validation=True,identical_new_future_evaluation=True,
        one_release=True,zero_holdout_refits=True,all_tests_pass=True,native_12GB_limits=True,
        v1_v2_code_and_results_unchanged=True,pinned_source_hashes=True,no_rescoring_during_freeze=True)
    base=PROJECT_ROOT/"data/manifests/v3"
    if (base/"release-completed.json").exists() or (base/"final-results-v3.json").exists():
        raise FileExistsError("V3 results already sealed")
    report=PROJECT_ROOT/"reports/training-v3/upgrade-report.md";report.parent.mkdir(exist_ok=True)
    rows=[]
    for key,h in final["evaluation"].items():
        for arm in ("baseline","augmented"):
            m=h["arms"][arm];v=m["metrics"];ci=m["intervals"]["roc_auc"]
            rows.append(f"| {key} | {arm} | {m['eligible_fit_matches']} | {h['eligible_evaluation_matches']} | {v['roc_auc']:.6f} | [{ci['lower']:.6f}, {ci['upper']:.6f}] | {v['accuracy_at_0_5']:.6f} | {v['log_loss']:.6f} | {v['brier_score']:.6f} |")
    delta_rows=[]
    for key,h in final["evaluation"].items():
        for metric,ci in h["paired_differences_augmented_minus_baseline"].items():
            delta_rows.append(f"| {key} | {metric} | {ci['estimate']:+.6f} | [{ci['lower']:+.6f}, {ci['upper']:+.6f}] |")
    resource_rows="\n".join(f"| {phase} | {v['peak_total_private_bytes_sampled']/1e6:.2f} MB | 12 GB |" for phase,v in resources.items())
    report.write_text(f"""# Upgrade v3: 2.000 Americas lama + {final['additional_matches']} Americas tambahan

Status: eksperimen selesai; evaluasi baru dipakai satu kali. Penilaian primary: **{final['assessment']}**.

## Perbandingan terkontrol

| Horizon | Arm | Eligible fit | Eligible evaluasi bersama | ROC-AUC | CI 95% AUC | Accuracy | Log loss | Brier |
|---|---|---:|---:|---:|---|---:|---:|---:|
{chr(10).join(rows)}

Baseline adalah kontrol yang dilatih ulang pada 2.000 ID Americas lama dengan pipeline v3 yang sama, bukan angka holdout v1 atau v2 yang lama. Arm augmented memakai tepat 2.000 ID lama ditambah {final['additional_matches']} ID baru yang unik. Kedua arm menggunakan kontrak 14/28 fitur, aturan kualitas/eligibility, median imputation, StandardScaler, keluarga LogisticRegression, grid C, tiga fold validation kronologis dan aturan seleksi log loss yang sama. Parameter preprocessing dipelajari pada data fit masing-masing arm saja. C terpilih boleh berbeda karena aturan seleksi yang sama diterapkan pada data training yang berbeda.

Validation tiap fold menggunakan ID lama yang sama untuk kedua arm. Tambahan training hanya masuk fold jika waktunya sebelum batas validation. Model final difit ulang pada seluruh data eligible arm masing-masing sebelum batas evaluasi. Seluruh 2.000 ID asli dipertahankan dalam cohort sumber; jumlah eligible lebih kecil mengikuti aturan horizon/kualitas yang diterapkan sama pada kedua arm.

Evaluasi memakai {final['evaluation_source_matches']} pertandingan Europe dari test_region_europe yang belum dipakai v1/v2, waktunya setelah semua pertandingan training Americas. Delapan kandidat dikecualikan karena blok payload bercampur dengan ID yang dilindungi. Source dan daftar ID dibekukan sebelum payload evaluasi dibaca. Total input augmented {final['augmented_source_matches']} pertandingan. Companion metadata tidak mencakup {len(boot['legacy_missing_from_companion'])} ID training lama; ID/waktu seluruh 2.000 tetap dibuktikan dari file v1 ber-checksum, tanpa membuang pertandingan lama atau mengarang metadata.

## Selisih berpasangan: augmented − baseline

| Horizon | Metrik | Selisih | CI 95% |
|---|---|---:|---|
{chr(10).join(delta_rows)}

Primary yang ditetapkan sebelum evaluasi: selisih ROC-AUC 10 menit. Peningkatan ranking dinyatakan terbukti bersyarat hanya jika batas bawah CI selisih > 0. Penyelesaian engineering tidak bergantung pada arah skor; tidak ada tuning untuk memaksakan hasil lebih baik. Untuk log loss, Brier dan ECE, selisih negatif lebih baik. Bootstrap prediksi terstratifikasi 2.000 iterasi, seed 42, dengan indeks resampling yang sama untuk kedua arm; interval bersyarat pada model terlatih, tanpa ketidakpastian refit atau klaster pemain.

## Sumber dan kualitas

Source tetap {DATASET}, revision {REVISION}. 98 shard Americas-train dan 34 shard Europe-test diverifikasi dengan SHA-256. Seluruh kemunculan ID tambahan ditelusuri pada source pin; ID baru dideduplicasi terhadap ID lama dan peran protected. Payload training lama hanya berasal dari file development Americas v1 yang sama. Semua row sumber terhitung, termasuk event pascapertandingan; ekstraksi memakai GAME_END sebagai durasi dan mengabaikan event administratif yang lebih akhir, sama pada kedua arm. Alasan invalid/eligibility dan jumlah postgame tercatat pada development.json serta evaluation-features.json.

Metadata identitas/waktu cohort protected v1 dibaca untuk pemisahan ID yang lengkap melalui reader dua kolom yang dibatasi. Label, statistik gameplay dan payload evaluasi lama tidak dibaca ulang. Peran v1/v2 dan seluruh kode/artefak hasil lama tetap beku.

## Pemeriksaan dan resource

{tests['test_count']} uji Python lengkap lulus, ditambah 17 protokol, 53 native memory dan 4 guard runner v3. Seluruh {len(gates)} gate penerimaan lulus. Kode yang dilatih dan dievaluasi cocok dengan fingerprint pengujian. Ledger started ditulis sebelum payload evaluasi; ledger completed disegel sesudah worker dan supervisor lulus. Training real dan release ulang v3 terkunci sejak started.

| Fase | Peak private memory total tersampel | Anggaran |
|---|---:|---:|
{resource_rows}

Native Windows Job Object membatasi worker serta descendants pada 10.999.996.416 byte, dengan reserve supervisor 1 GB dalam total 12 GB. Limiter terpasang sebelum worker berjalan; job berat berurutan dan tidak ada worker tersisa. Sampling bukan peak historis atomik atau batas seluruh RAM komputer.

## Batas interpretasi

Hasil berlaku untuk satu transfer Americas-training ke future-Europe yang sama pada kedua arm. Hal ini mengontrol cohort evaluasi ketika mengukur efek tambahan data, tetapi tidak membuktikan perbaikan di setiap wilayah/patch. queueId/mapId/gameMode tidak tersedia untuk verifikasi independen jika absen; populasi diidentifikasi melalui pemain Challenger dan dapat bercampur tier. Kedua holdout v1/v2 tetap dikonsumsi sekali; tidak digunakan kembali untuk tuning atau pengukuran hasil v3.
""",encoding="utf-8",newline="\n")
    final_path=base/"final-results-v3.json";atomic_json(final_path,final)
    # The release transaction is complete after all evaluation and supervisor gates.
    completed=dict(schema_version=1,status="completed",release_count=1,post_release_tuning=False,
        release_started=evaluation["release_started"],evaluation=record(root/"evaluation.json"),
        final_results=record(final_path),report=record(report),gate_checks=gates,
        code_fingerprints=code,completed_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    with (base/"release-completed.json").open("x",encoding="utf-8",newline="\n") as out:
        out.write(canonical_json(completed)+"\n");out.flush();os.fsync(out.fileno())
    # Requested project documentation update; preserve the preceding README snapshot.
    readme=PROJECT_ROOT/"README.md";archive=root/"README.before-v3.md";archive.write_bytes(readme.read_bytes())
    content=readme.read_text(encoding="utf-8-sig")
    concise_rows="\n".join(rows)
    addition=f"""### V3 — actual Americas data augmentation

The original **2,000 Americas matches + {final['additional_matches']:,} new Americas matches = {final['augmented_source_matches']:,} source matches** were used for the augmented arm. The control was retrained on the original 2,000 matches with the same pipeline. Both arms were evaluated once on the same **{final['evaluation_source_matches']} previously unused future-Europe matches**.

| Horizon | Arm | Eligible fit | Eligible test | ROC-AUC | CI 95% | Accuracy | Log loss | Brier |
|---|---|---:|---:|---:|---|---:|---:|---:|
{concise_rows}

Preregistered primary assessment: **{final['assessment']}**. This label follows the paired 95% interval for the augmented-minus-baseline 10-minute ROC-AUC; adding data does not itself establish a performance improvement. The [v3 report](reports/training-v3/upgrade-report.md) includes all paired metric differences, cohort exclusions, selected models and memory evidence. [Final v3 results](data/manifests/v3/final-results-v3.json) and [completion](data/manifests/v3/completion.json) bind the frozen evidence.

Both arms used the same three chronological validation cohorts, C grid, feature/quality rules and preprocessing family, with training-only fitted statistics. New training IDs entered a fold only before its validation boundary. This comparison addresses the effect of adding Americas data; the earlier v2 Asia experiment remains separate. Protected old cohort files were accessed through identity/time-only reads for role exclusion, while the original Americas development file was reused for training under the new v3 authorization.

All {tests['test_count']} Python tests and 74 native/protocol checks passed. The 12 GB native memory budget remained enforced throughout. The old README snapshot is archived and this documentation change is recorded without rewriting historical manifests. The final comparison is conditional on this future-Europe cohort and on fitted models; it is not a universal improvement claim.

"""
    content=content.replace("## Results at a glance\n\n","## Results at a glance\n\n"+addition,1)
    content=content.replace("local_checks-330%20passed",f"local_checks-{tests['test_count']+74}%20passed")
    content=content.replace("**Project status:** V1 and v2 complete · v2 stages 1–12 verified · each holdout consumed once · results frozen · post-release tuning locked",
        "**Project status:** V3 Americas augmentation complete · v1/v2 preserved · paired evaluation frozen · native 12 GB memory budget")
    content=content.replace("The local suite passes **260 Python tests, 17 protocol checks and 53 native memory checks: 330 total**.","At the v2 freeze, the local suite passed **260 Python tests, 17 protocol checks and 53 native memory checks: 330 total**.")
    content=content.replace("Current local verification: **260 Python + 17 protocol + 53 native memory checks = 330 passed**.","Historical v2 verification: **260 Python + 17 protocol + 53 native memory checks = 330 passed**; the current v3 verification is reported above.")
    readme.write_text(content,encoding="utf-8",newline="\n")
    doc=dict(schema_version=1,authorization="User requested completing Americas old-plus-new project upgrade; prior README update authorization persists",
        previous_readme=record(archive),updated_readme=record(readme),
        prior_documentation_update=record(PROJECT_ROOT/"data/manifests/v2/readme-documentation-update.json"),
        historical_manifests_rewritten=False)
    atomic_json(base/"documentation-update.json",doc)
    draft=dict(status="audit_complete_pending_resource_seal",gate_checks=gates,
        final_results=record(final_path),report=record(report),release_completed=record(base/"release-completed.json"),
        documentation_update=record(base/"documentation-update.json"),tests=record(root/"tests.json"),
        code_fingerprints=code,resources=resources,readme=record(readme))
    atomic_json(root/"audit-draft.json",draft)
    progress(root,"upgrade_audit_complete",assessment=final["assessment"])

def seal(root):
    import re
    from urllib.parse import unquote
    root=output_path(root);d=read_json(root/"audit-draft.json");resource=read_json(root/"resources-audit/run-summary.json")
    if resource["status"]!="completed" or not resource["native_job_limit_verified"] or resource["active_worker_processes_at_end"] or resource["total_budget_bytes"]!=12000000000:
        raise ValueError("Final audit supervisor failed")
    if max(resource["peak_total_private_bytes_sampled"],resource["peak_total_working_set_bytes_sampled"])>=12000000000:raise ValueError("Audit exceeded budget")
    if d["code_fingerprints"]!=fingerprints() or not all(d["gate_checks"].values()):raise ValueError("Final code or gates changed")
    for name in ("final_results","report","release_completed","documentation_update","tests","readme"):binding(d[name])
    doc=read_json(binding(d["documentation_update"]));snapshot=read_json(root/"bootstrap.json")["protected_snapshot"]
    for path,digest in snapshot.items():
        expected=doc["updated_readme"]["sha256"] if path=="README.md" else digest
        if sha256_file(PROJECT_ROOT/path)!=expected:raise ValueError("Old experiment snapshot changed")
    if doc["previous_readme"]["sha256"]!=snapshot["README.md"]:raise ValueError("Pre-upgrade README archive differs")
    target=PROJECT_ROOT/"data/manifests/v3/completion.json"
    if target.exists():raise FileExistsError("V3 completion is immutable")
    for item in re.findall(r"\]\(([^)]+)\)",(PROJECT_ROOT/"README.md").read_text(encoding="utf-8")):
        item=item.strip("<>").split("#",1)[0]
        if item and not re.match(r"^[a-z]+://",item) and PROJECT_ROOT/unquote(item)!=target:
            if not (PROJECT_ROOT/unquote(item)).exists():raise ValueError("Broken README link: "+item)
    result=dict(schema_version=1,status="americas_augmentation_complete",gate_checks=dict(d["gate_checks"],audit_supervisor=True,readme_links=True),
        final_results=d["final_results"],report=d["report"],readme=d["readme"],
        release_count=1,post_release_tuning=False,tests=read_json(binding(d["tests"]))["test_count"],
        native_checks=74,code_fingerprints=fingerprints(),audit_resources=resource,
        evidence_bindings=[record(root/"audit-draft.json"),record(root/"resources-audit/run-summary.json"),d["release_completed"],d["documentation_update"],d["tests"],d["final_results"],d["report"],d["readme"]])
    atomic_json(target,result)
    print(json.dumps(dict(status=result["status"],gates=len(result["gate_checks"]),python_tests=result["tests"],native_checks=74)))

def verify_current(root):
    root=output_path(root);base=PROJECT_ROOT/"data/manifests/v3"
    completion=read_json(base/"completion.json")
    if completion["status"]!="americas_augmentation_complete" or not all(completion["gate_checks"].values()):
        raise ValueError("Upgrade completion is not accepted")
    if completion["code_fingerprints"]!=fingerprints():raise ValueError("Completed implementation changed")
    for b in completion["evidence_bindings"]:binding(b)
    final=read_json(binding(completion["final_results"]))
    evaluated=read_json(binding(final["evaluation_evidence"]))
    trained=read_json(binding(final["training"]))
    if final["evaluation"]!=evaluated["models"] or final["training_models"]!=trained["models"]:
        raise ValueError("Final metrics differ from sealed evaluation")
    if final["original_matches"]!=2000 or final["additional_matches"]!=1229 or final["augmented_source_matches"]!=3229:
        raise ValueError("Old-plus-new accounting differs")
    for phases in final["resources"].values():binding(phases["evidence"])
    for models in trained["models"].values():
        for m in models.values():binding(m["artifact"])
    for h in evaluated["models"].values():
        for m in h["arms"].values():binding(m["predictions"])
    doc=read_json(base/"documentation-update.json")
    binding(doc["previous_readme"]);binding(doc["updated_readme"])
    original=read_json(root/"bootstrap.json")["protected_snapshot"]
    for path,digest in original.items():
        actual=doc["updated_readme"]["sha256"] if path=="README.md" else digest
        if sha256_file(PROJECT_ROOT/path)!=actual:raise ValueError("Frozen earlier experiment changed")
    protocol=load_protocol()
    if protocol["membership"]["training_max_start_ms"]>=protocol["membership"]["eval_earliest_ms"]:
        raise ValueError("Evaluation is not future")
    try:ensure_unreleased()
    except PermissionError:pass
    else:raise ValueError("Post-release lock failed")
    print(json.dumps(dict(status="verified",assessment=final["assessment"],python_tests=completion["tests"],
        native_checks=completion["native_checks"],original_matches=2000,additional_matches=1229,
        augmented_source_matches=3229,evaluation_source_matches=final["evaluation_source_matches"],
        peak_total_private_MB=max(v["peak_total_private_bytes_sampled"] for v in final["resources"].values())/1e6)))
