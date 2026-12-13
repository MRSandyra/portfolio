# Hasil akhir training v2 — tahap 12
Status final_holdout_consumed, release_count 1. Model, hyperparameter, preprocessing, fitur, threshold dan kalibrasi sudah dibekukan sebelum release. Dataset tidak ditambah: source gptilt/lol-ultimate-events-challenger-10m, revision b7f92499d7efd7990e40c992d305e099c12e8374, split train_region_asia; enrollment sama dengan tahap 9 dan 10.

| Model | Eligible holdout | Metrik | Estimasi | CI 95% |
| --- | ---: | --- | ---: | --- |
| early_10m | 421 | accuracy_at_0_5 | 0.745843 | [0.703088, 0.786223] |
| early_10m | 421 | brier_score | 0.180426 | [0.162574, 0.199774] |
| early_10m | 421 | expected_calibration_error_10_bins | 0.047078 | [0.036525, 0.095500] |
| early_10m | 421 | log_loss | 0.539514 | [0.496006, 0.585754] |
| early_10m | 421 | roc_auc | 0.804674 | [0.761992, 0.844367] |
| mid_20m | 329 | accuracy_at_0_5 | 0.778116 | [0.732523, 0.823708] |
| mid_20m | 329 | brier_score | 0.148167 | [0.125361, 0.174026] |
| mid_20m | 329 | expected_calibration_error_10_bins | 0.058683 | [0.041918, 0.108720] |
| mid_20m | 329 | log_loss | 0.448905 | [0.387132, 0.517980] |
| mid_20m | 329 | roc_auc | 0.866978 | [0.824077, 0.903588] |

10 menit memakai seluruh holdout yang eligible pada 10 menit sebagai estimasi utama. 20 menit memakai seluruh holdout yang eligible pada 20 menit. Perbandingan sekunder pada 329 ID identik yang mencapai 20 menit: delta ROC-AUC 20m−10m = 0.133504, CI 95% [0.083683, 0.186249]. Ini tidak menggantikan estimasi utama 10 menit.

Bootstrap terstratifikasi berdasarkan label, 2.000 iterasi dengan seed 42 dan interval persentil 95%; pasangan menggunakan indeks resampling yang sama. Interval hanya mencakup variasi sampel prediksi dengan model tetap, bukan ketidakpastian akibat refit. ECE memakai 10 bin probabilitas lebar sama; accuracy memakai threshold 0,5; probabilitas tidak dikalibrasi.

## Akuntansi data
448 pertandingan holdout didaftarkan sejak enrollment. 7 dikecualikan berdasarkan indeks identitas karena sumber lengkap memerlukan pembacaan blok yang mengandung ID v1/tidak terdaftar; 441 pertandingan diproses. Quality counts: {'committed_parts': 4, 'conflicting_events': 0, 'duplicate_events': 0, 'eligible_10m': 421, 'eligible_20m': 329, 'excluded_10m': 20, 'excluded_20m': 112, 'invalid_matches': 17, 'matches_pending': 0, 'matches_seen': 441, 'matches_written': 441, 'rows_seen': 560399, 'unique_events': 560399, 'valid_matches': 424}. Jumlah eligible berbeda dari jumlah terdaftar karena cakupan, kualitas pertandingan dan durasi/snapshot minimum. Tidak ada penambahan pertandingan atau perubahan split.

## Batas interpretasi
Evaluasi ini merupakan holdout temporal historis Asia dari sumber Challenger; populasi dapat bercampur tier. queueId/mapId/gameMode belum tersedia untuk verifikasi independen per pertandingan. V1 dilatih pada Americas dan dievaluasi pada holdout Europe dengan rancangan berbeda. Angka v2 tidak boleh dipakai sebagai klaim peningkatan adil terhadap v1 atau sebagai bukti generalisasi lintas wilayah/periode lain.

## Reproduksibilitas dan penguncian
Ledger started ditulis sebelum payload, ledger completed ditulis setelah evaluasi dan pemeriksaan supervisor lulus. Bundle stage 10 tidak berubah. Training real dan release ulang dikunci, termasuk saat ledger started belum completed. Tahap 12 menyalin metrik, interval dan checksum dari evidence stage 11; tidak membaca tabel prediksi, tidak menjalankan inference, tidak menghitung ulang metrik dan tidak melakukan fit. V1 tetap utuh dan holdout v1 tidak dibaca. Status lama sengaja tidak ditulis ulang.

Bukti utama: data/manifests/v2/final-results-v2.json, stage-11-completion.json, holdout-release-started.json, holdout-release-completed.json dan stage-12-completion.json. Pemeriksaan serta memori tahap 11 dicatat pada laporan tahap 11; tahap 12 berjalan sebagai worker pembekuan artefak di bawah supervisor native yang sama dengan anggaran 12 GB. Ringkasan resource tahap 12 diikat pada completion setelah worker berakhir.
