# Upgrade v3: 2.000 Americas lama + 1229 Americas tambahan

Status: eksperimen selesai; evaluasi baru dipakai satu kali. Penilaian primary: **established_conditional_early_auc_improvement**.

## Perbandingan terkontrol

| Horizon | Arm | Eligible fit | Eligible evaluasi bersama | ROC-AUC | CI 95% AUC | Accuracy | Log loss | Brier |
|---|---|---:|---:|---:|---|---:|---:|---:|
| early_10m | baseline | 1964 | 765 | 0.799308 | [0.767528, 0.829236] | 0.724183 | 0.547148 | 0.184142 |
| early_10m | augmented | 3183 | 765 | 0.802644 | [0.770868, 0.832263] | 0.725490 | 0.541597 | 0.182120 |
| mid_20m | baseline | 1636 | 630 | 0.873998 | [0.847500, 0.899144] | 0.782540 | 0.441335 | 0.145498 |
| mid_20m | augmented | 2640 | 630 | 0.878161 | [0.852098, 0.903189] | 0.784127 | 0.434244 | 0.142964 |

Baseline adalah kontrol yang dilatih ulang pada 2.000 ID Americas lama dengan pipeline v3 yang sama, bukan angka holdout v1 atau v2 yang lama. Arm augmented memakai tepat 2.000 ID lama ditambah 1229 ID baru yang unik. Kedua arm menggunakan kontrak 14/28 fitur, aturan kualitas/eligibility, median imputation, StandardScaler, keluarga LogisticRegression, grid C, tiga fold validation kronologis dan aturan seleksi log loss yang sama. Parameter preprocessing dipelajari pada data fit masing-masing arm saja. C terpilih boleh berbeda karena aturan seleksi yang sama diterapkan pada data training yang berbeda.

Validation tiap fold menggunakan ID lama yang sama untuk kedua arm. Tambahan training hanya masuk fold jika waktunya sebelum batas validation. Model final difit ulang pada seluruh data eligible arm masing-masing sebelum batas evaluasi. Seluruh 2.000 ID asli dipertahankan dalam cohort sumber; jumlah eligible lebih kecil mengikuti aturan horizon/kualitas yang diterapkan sama pada kedua arm.

Evaluasi memakai 778 pertandingan Europe dari test_region_europe yang belum dipakai v1/v2, waktunya setelah semua pertandingan training Americas. Delapan kandidat dikecualikan karena blok payload bercampur dengan ID yang dilindungi. Source dan daftar ID dibekukan sebelum payload evaluasi dibaca. Total input augmented 3229 pertandingan. Companion metadata tidak mencakup 41 ID training lama; ID/waktu seluruh 2.000 tetap dibuktikan dari file v1 ber-checksum, tanpa membuang pertandingan lama atau mengarang metadata.

## Selisih berpasangan: augmented − baseline

| Horizon | Metrik | Selisih | CI 95% |
|---|---|---:|---|
| early_10m | accuracy_at_0_5 | +0.001307 | [-0.006536, +0.009150] |
| early_10m | brier_score | -0.002022 | [-0.003047, -0.000918] |
| early_10m | expected_calibration_error_10_bins | -0.000054 | [-0.021356, +0.018325] |
| early_10m | log_loss | -0.005550 | [-0.008105, -0.002721] |
| early_10m | roc_auc | +0.003336 | [+0.000615, +0.006002] |
| mid_20m | accuracy_at_0_5 | +0.001587 | [-0.007976, +0.012698] |
| mid_20m | brier_score | -0.002534 | [-0.004613, -0.000523] |
| mid_20m | expected_calibration_error_10_bins | +0.004177 | [-0.021148, +0.018001] |
| mid_20m | log_loss | -0.007091 | [-0.012467, -0.001992] |
| mid_20m | roc_auc | +0.004162 | [+0.000805, +0.007731] |

Primary yang ditetapkan sebelum evaluasi: selisih ROC-AUC 10 menit. Peningkatan ranking dinyatakan terbukti bersyarat hanya jika batas bawah CI selisih > 0. Penyelesaian engineering tidak bergantung pada arah skor; tidak ada tuning untuk memaksakan hasil lebih baik. Untuk log loss, Brier dan ECE, selisih negatif lebih baik. Bootstrap prediksi terstratifikasi 2.000 iterasi, seed 42, dengan indeks resampling yang sama untuk kedua arm; interval bersyarat pada model terlatih, tanpa ketidakpastian refit atau klaster pemain.

## Sumber dan kualitas

Source tetap gptilt/lol-ultimate-events-challenger-10m, revision b7f92499d7efd7990e40c992d305e099c12e8374. 98 shard Americas-train dan 34 shard Europe-test diverifikasi dengan SHA-256. Seluruh kemunculan ID tambahan ditelusuri pada source pin; ID baru dideduplicasi terhadap ID lama dan peran protected. Payload training lama hanya berasal dari file development Americas v1 yang sama. Semua row sumber terhitung, termasuk event pascapertandingan; ekstraksi memakai GAME_END sebagai durasi dan mengabaikan event administratif yang lebih akhir, sama pada kedua arm. Alasan invalid/eligibility dan jumlah postgame tercatat pada development.json serta evaluation-features.json.

Metadata identitas/waktu cohort protected v1 dibaca untuk pemisahan ID yang lengkap melalui reader dua kolom yang dibatasi. Label, statistik gameplay dan payload evaluasi lama tidak dibaca ulang. Peran v1/v2 dan seluruh kode/artefak hasil lama tetap beku.

## Pemeriksaan dan resource

283 uji Python lengkap lulus, ditambah 17 protokol, 53 native memory dan 4 guard runner v3. Seluruh 13 gate penerimaan lulus. Kode yang dilatih dan dievaluasi cocok dengan fingerprint pengujian. Ledger started ditulis sebelum payload evaluasi; ledger completed disegel sesudah worker dan supervisor lulus. Training real dan release ulang v3 terkunci sejak started.

| Fase | Peak private memory total tersampel | Anggaran |
|---|---:|---:|
| bootstrap-verified | 274.24 MB | 12 GB |
| index | 308.10 MB | 12 GB |
| enroll | 260.75 MB | 12 GB |
| tests | 475.21 MB | 12 GB |
| prepare | 381.97 MB | 12 GB |
| train | 340.98 MB | 12 GB |
| release | 349.19 MB | 12 GB |

Native Windows Job Object membatasi worker serta descendants pada 10.999.996.416 byte, dengan reserve supervisor 1 GB dalam total 12 GB. Limiter terpasang sebelum worker berjalan; job berat berurutan dan tidak ada worker tersisa. Sampling bukan peak historis atomik atau batas seluruh RAM komputer.

## Batas interpretasi

Hasil berlaku untuk satu transfer Americas-training ke future-Europe yang sama pada kedua arm. Hal ini mengontrol cohort evaluasi ketika mengukur efek tambahan data, tetapi tidak membuktikan perbaikan di setiap wilayah/patch. queueId/mapId/gameMode tidak tersedia untuk verifikasi independen jika absen; populasi diidentifikasi melalui pemain Challenger dan dapat bercampur tier. Kedua holdout v1/v2 tetap dikonsumsi sekali; tidak digunakan kembali untuk tuning atau pengukuran hasil v3.
