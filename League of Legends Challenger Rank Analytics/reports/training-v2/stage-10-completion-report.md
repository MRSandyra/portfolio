# Tahap 10 selesai: refit model tetap pada development gabungan

Waktu: 12-12-2026 18:08 WIB.

Tahap 10 menjalankan refit preprocessing dan LogisticRegression terpilih pada gabungan train+validation eligible, sesuai protokol beku. Sumber tetap gptilt/lol-ultimate-events-challenger-10m, revision b7f92499d7efd7990e40c992d305e099c12e8374, split train_region_asia. Cohort Asia, enrollment, fitur dan pembagian waktu tahap 9 dipertahankan; eksperimen ini tidak menjadi pembandingan terkontrol terhadap v1.

## Model hasil refit

| Model | Pertandingan refit eligible | Fitur | C tetap | Iterasi |
| --- | ---: | ---: | ---: | ---: |
| early_10m | 2327 | 14 | 0.1 | 15 |
| mid_20m | 1767 | 28 | 0.1 | 19 |

Hanya dua fit dijalankan. C dipilih sebelumnya pada tahap 9 dan tidak dicari ulang. Median imputation dan StandardScaler difit ulang pada development gabungan eligible. Metadata waktu setiap pertandingan dicocokkan dengan enrollment dan seluruh ID harus berada pada train/validation sebelum batas holdout.

Bundle memuat urutan fitur, preprocessing, classifier, checksum membership fit, batas holdout, kelas [0,1], threshold tetap 0,5 dan kalibrasi null. Reload joblib memberikan probabilitas identik pada dry run numerik. Dry run ini bukan penilaian performa: tidak ada ROC-AUC, log loss, atau skor evaluasi baru setelah validation ikut digunakan untuk refit.

## Resource dan pemeriksaan

- Anggaran 12.000.000.000 byte; worker job efektif 10,999,996,416 byte dan cadangan supervisor 1.000.000.000 byte.
- Peak private memory total tersampel 362,835,968 byte (362.84 MB desimal).
- Working set total terbesar tersampel 553,185,280 byte. Sampling bukan peak historis atomik atau cap seluruh RAM fisik.
- Durasi worker 13.58 detik; dua model dilatih berurutan.
- 234 uji Python, 17 pemeriksaan protokol dan 49 pemeriksaan memori lulus.
- 12 gate penyelesaian lulus, audit I/O nol pelanggaran, 89 checksum v1 dan 11 ikatan protokol tetap valid.
- Seluruh worker selesai; limiter dipasang sebelum worker berjalan.
- Menggunakan kembali 20 bagian fitur yang disegel tahap 9; tidak mengulang parsing jutaan event.

## Holdout dan kelanjutan

Raw holdout v1 serta payload holdout v2 tetap tersegel. Refit diblokir jika salah satu marker release yang didaftarkan sudah ada, termasuk release yang belum selesai. Manifest inference mencantumkan path marker untuk tahapan evaluasi berikutnya.

Tahap 10 tidak mengotorisasi pembacaan holdout. Tahap berikutnya memerlukan ledger release sebelum pembacaan, adapter/verifier release yang diuji, serta evaluasi sekali sesuai protokol. Batas verifikasi queueId/mapId/gameMode dari sumber yang sama tetap dinyatakan; nilainya tidak dikarang.

## Bukti

- Status: data/manifests/v2/stage-10-completion.json.
- Run: artifacts/training-v2/stage10-real-refit-9b7ab7e333924f588cbe605b43930421.
- Manifest inference: artifacts/training-v2/stage10-real-refit-9b7ab7e333924f588cbe605b43930421/worker/stage10-inference.json.
- Regresi: artifacts/training-v2/stage10-regression-f9f56980cff342189dcb8a7beae589a3.
- Predecessor: data/manifests/v2/stage-9-completion.json.

Kode tahap sebelumnya tetap sama. Tahap 10 hanya menambahkan extension yang eksplisit, terikat checksum, dan cocok antara pengujian serta run nyata.
