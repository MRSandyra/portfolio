# Tahap 9 selesai: development penuh dan pemilihan model

Waktu: 12-12-2026 17:07 WIB.

Dataset tetap gptilt/lol-ultimate-events-challenger-10m, revision b7f92499d7efd7990e40c992d305e099c12e8374, split train_region_asia. Tahap 9 memproses 2469 pertandingan development dan 3,066,136 event dari rencana beku. Seluruh 13 gate penyelesaian lulus.

## Data dan kualitas

Sebanyak 2076 ID train dan 393 ID validation diproses sebelum kelayakan fitur. Valid 2349; invalid 120. Eligible 10 menit 2327; eligible 20 menit 1767. Seluruh event, identitas dan eksklusi direkonsiliasi; cutoff, membership, kontrak serta kebijakan sumber beku tidak diubah.

Sebanyak 66 ID development yang berbagi row group terlindungi tetap dikecualikan. Payload 448 anggota metadata holdout v2 dan raw holdout v1 tetap tersegel. Verifier menghitung ulang metadata identitas/timestamp seluruh sumber; adapter menolak row group non-development sebelum decoding payload.

## Model development

Enam fit LogisticRegression dijalankan berurutan: C=0.01, 0.1, 1 pada kedua horizon. Median imputation dan StandardScaler hanya dipelajari dari train eligible. Pemilihan memakai log loss validation, kemudian Brier, ROC-AUC dan C lebih kecil dengan toleransi beku. Semua kandidat konvergen dan probabilitas model terpilih tetap identik setelah serialisasi.

| Model | Train eligible | Validation eligible | C terpilih | ROC-AUC validation | Log loss validation |
| --- | ---: | ---: | ---: | ---: | ---: |
| early_10m | 1958 | 369 | 0.1 | 0.8430 | 0.4991 |
| mid_20m | 1495 | 272 | 0.1 | 0.9057 | 0.3891 |

Ini merupakan hasil validation development. Model terpilih masih difit pada train; refit train+validation dan evaluasi holdout belum dilakukan. Pilihan C dan artefak disegel dalam stage9-selection.json. Tidak ada kalibrasi maupun fallback SGD karena tidak terjadi kegagalan memori.

## Resource dan pemeriksaan

- Anggaran total 12.000.000.000 byte; worker job efektif 10,999,996,416 byte dan cadangan supervisor 1.000.000.000 byte.
- Peak private memory total tersampel 606,736,384 byte (606.74 MB desimal).
- Peak working set tersampel 816,549,888 byte. Sampling bukan peak historis atomik.
- Durasi worker 857.12 detik; pipeline 739.80 detik.
- Throughput pipeline 4144.5 event/detik.
- Disk artefak worker 14,523,751,709 byte.
- Batch 5.000 event, part 128 pertandingan, satu worker berat; limiter dipasang sebelum worker berjalan. Tidak ada worker tersisa.
- 221 uji Python, 17 pemeriksaan protokol dan 49 pemeriksaan memori lulus; audit I/O nol pelanggaran.
- Seluruh 89 checksum v1 dan 11 ikatan protokol tetap valid.

Kode tahap 1-8 tetap sama. Transisi hanya menambahkan modul, runner, pengujian dan finalizer tahap 9 yang eksplisit. Checksum kode pengujian cocok dengan run nyata. queueId/mapId/gameMode tetap tidak terverifikasi per pertandingan ketika tidak tersedia; nilainya tidak dikarang.

## Bukti

- Status: data/manifests/v2/stage-9-completion.json.
- Run: artifacts/training-v2/stage9-real-development-2d22def354d14b8b9e1adb67af23f1d3.
- Pemilihan model: artifacts/training-v2/stage9-real-development-2d22def354d14b8b9e1adb67af23f1d3/worker/stage9-selection.json.
- Regresi: artifacts/training-v2/stage9-regression-2dfb32630e014ab397fe02b407e60a5b.
- Dataset, enrollment, pembagian waktu dan holdout mengikuti hasil audit tahap 1-8.

Tahap 9 selesai. Berikutnya adalah refit parameter terpilih dan tahapan evaluasi sesuai protokol; holdout tidak dibuka pada tahap ini.
