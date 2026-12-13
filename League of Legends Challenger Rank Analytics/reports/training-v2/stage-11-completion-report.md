# Tahap 11 selesai: evaluasi holdout v2 sekali
Sumber, revision dan cohort Asia tetap sama dengan tahap 9–10. Tidak ada pertandingan ditambahkan atau training baru.

| Model | Eligible holdout | ROC-AUC | CI 95% | Log loss |
| --- | ---: | ---: | --- | ---: |
| early_10m | 421 | 0.804674 | [0.761992, 0.844367] | 0.539514 |
| mid_20m | 329 | 0.866978 | [0.824077, 0.903588] | 0.448905 |

Holdout metadata terdaftar 448; 7 dikecualikan karena cakupan lengkap berbagi blok dengan identitas terlindungi. Sebanyak 441 diproses dengan seluruh kemunculan event pada source pin yang sama. Pengecualian cakupan ditentukan dari metadata identitas sebelum payload dibaca. Quality/eligibility tetap memakai extractor beku. Rincian alasan ada di quality-report.json.

Release dimulai melalui ledger eksklusif sebelum pembacaan payload. Hanya dua panggilan predict_proba (satu per model); nol fit, nol tuning, kalibrasi tetap null dan threshold 0,5. Bootstrap prediksi terstratifikasi 2.000 iterasi, seed 42, CI persentil 95%, berurutan, tanpa refit. Interval bersyarat pada model terlatih.

Peak total private memory tersampel 384.29 MB, dalam anggaran 12 GB. 260 uji Python, 17 uji protokol dan 53 uji memori lulus; 17 gate lulus. Native limiter terpasang sebelum worker berjalan, seluruh worker selesai. Audit I/O nol pelanggaran dan checksum v1 tetap valid.

Perbandingan horizon sekunder memakai ID yang sama yang eligible pada 20 menit. Hasil Asia ini tidak membuktikan peningkatan terkontrol terhadap v1 Americas/holdout Europe. queueId/mapId/gameMode belum tersedia untuk verifikasi per pertandingan; tidak diisi nilai rekaan. Populasi berasal dari pertandingan yang diidentifikasi lewat pemain Challenger, bukan jaminan semua peserta Challenger.

Payload holdout v1 tidak dibaca. Payload v2 telah digunakan sekali dan dikunci; pengulangan release maupun training real melalui admission ditolak, termasuk setelah release tidak lengkap. Pemulihan sealing hanya memakai laporan evaluasi/checksum yang telah selesai, tanpa inference atau pembacaan payload ulang.
