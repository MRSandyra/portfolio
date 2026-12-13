# Tahap 8 selesai; tahap 9 siap dimulai

Waktu: 12-12-2026 16:21 WIB.

Profiling 450 pertandingan development nyata selesai menggunakan dataset yang sama, `gptilt/lol-ultimate-events-challenger-10m`, revision `b7f92499d7efd7990e40c992d305e099c12e8374`, split `train_region_asia`. Seluruh gate penyelesaian lulus. Tahap 9 belum dijalankan.

## Penerimaan sumber dan pemisahan data

Indeks identitas mencakup seluruh 95 shard pada split sumber beku. Objek Parquet terkompresi dicache dan diverifikasi dengan SHA-256 dari Hub pada revision tersebut. Tahap indeks hanya mendekode identitas; payload baru dibaca setelah enrollment. Persiapan cache/indeks terpisah dari pengukuran worker profiling.

Manifest enrollment baru memuat 2983 pertandingan: 2088 train, 447 validation, dan 448 holdout. Batas validation adalah `1744221536683` epoch-ms dan batas holdout `1744702118374` epoch-ms. Pembagian mengikuti aturan timestamp 70/15/15 beserta perpindahan tie ke partisi berikutnya, sebelum outcome dibaca.

Sebanyak 105 ID diagnostik Asia v1 dikecualikan melalui proyeksi identitas dari artefak lama. Namespace platform memisahkan kandidat dari cohort Americas/Europe diagnostik; waktu seluruh kandidat mendahului interval holdout v1. Ada 246 ID companion tanpa cakupan dalam split event yang diindeks dan 23 ID event tanpa metadata companion; ID tersebut tidak didaftarkan.

Profiling memakai 350 anggota train dan 100 anggota validation. Sebelum payload setiap row group didekode, adapter membaca ulang identitasnya dan memastikan seluruh ID adalah anggota development yang terdaftar. Row group yang berbagi ID dengan holdout atau cohort v1 tidak dipakai. Jumlah baris per ID dicocokkan dengan indeks seluruh split untuk membuktikan cakupan lengkap.

## Hasil profiling nyata

| Ukuran | Nilai |
| --- | ---: |
| Pertandingan diproses | 450 |
| Baris event unik | 551,264 |
| Pertandingan valid | 430 |
| Pertandingan invalid, dikecualikan | 20 |
| Eligible pada 10 menit | 422 |
| Eligible pada 20 menit | 306 |
| Adapter sumber | 10.857 detik |
| Pipeline state dan ekstraksi | 81.180 detik |
| Seluruh worker profil | 110.079 detik |
| Seluruh supervisor | 112.502 detik |
| Throughput pipeline | 6790.6 event/detik |
| Disk artefak worker saat profil selesai | 2,611,480,945 byte |

| Fase pipeline | Detik |
| --- | ---: |
| extraction_seconds | 22.848 |
| read_seconds | 19.949 |
| state_seconds | 31.997 |
| write_seconds | 0.163 |

Pertandingan invalid tetap ditolak menurut extractor beku. Seluruh hitungan valid/invalid, eligible/excluded, dan identitas output direkonsiliasi. Ketidaklayakan pada satu horizon tidak diubah menjadi data pelatihan untuk horizon itu. Run awal berhenti pada gate implementasi yang terlalu ketat karena mensyaratkan nol pertandingan invalid; gate diperbaiki menjadi rekonsiliasi serta eksklusi yang eksplisit, tanpa mengubah aturan extractor atau membuang event setelah GAME_END agar pertandingan tampak valid.

Alasan kualitas dan eksklusi, yang dapat saling tumpang tindih:

- `10m` / `conflicting_same_time_snapshot`: 8
- `10m` / `invalid_match:events_after_game_end`: 20
- `20m` / `conflicting_same_time_snapshot`: 12
- `20m` / `horizon_not_reached`: 115
- `20m` / `invalid_10m_point`: 28
- `20m` / `invalid_match:events_after_game_end`: 20
- `20m` / `stale_snapshot`: 110
- `missing_feature` / `first_blood_side_10`: 2
- `missing_feature` / `first_blood_side_20`: 2
- `quality` / `events_after_game_end`: 20
- `quality` / `missing_or_ambiguous_feature:first_blood_side_10`: 2
- `quality` / `missing_or_ambiguous_feature:first_blood_side_20`: 2

## Baseline pengukuran resource

Masing-masing horizon menjalankan satu LogisticRegression dengan C=1 yang telah dipilih untuk profiling sebelum evaluasi. Imputer median dan scaler hanya difit pada train profil. Minimum 200 train dan 50 validation eligible serta kedua kelas dipenuhi untuk masing-masing horizon. Tidak ada seleksi hyperparameter, kalibrasi, atau evaluasi holdout. Angka validation berikut merupakan hasil baseline profil, bukan hasil final v2.

| Model | Train | Validation | Fitur | Validation ROC-AUC | Validation log loss | Preprocessing detik | Fit detik |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| early_10m | 324 | 98 | 14 | 0.8925 | 0.4227 | 0.042 | 0.002 |
| mid_20m | 243 | 63 | 28 | 0.9412 | 0.3168 | 0.003 | 0.002 |

## Memori dan verifikasi

Anggaran supervisor dan worker adalah 12.000.000.000 byte; batas commit Job Object worker/proses anak efektif 10,999,996,416 byte setelah page alignment, dengan cadangan supervisor 1.000.000.000 byte. Batas dipasang sebelum worker dijalankan. Peak total private memory yang tersampel adalah 420,843,520 byte (420.84 MB desimal); peak total working set tersampel 616,640,512 byte. Sampling bukan peak historis atomik, dan shared pages dapat dihitung berulang pada working set. Tidak ada proses worker tersisa.

Seluruh 206 pengujian Python, 17 pemeriksaan protokol, dan 49 pemeriksaan memori lulus, total 272 pemeriksaan. Pengujian baru mencakup penolakan payload holdout sebelum decoding, enrollment berubah, cakupan event yang kurang, rekonsiliasi eksklusi, serta imputer/scaler yang tidak belajar dari validation. Seluruh 89 checksum file/artefak v1 dan 11 ikatan protokol tetap valid. Audit I/O profil dan regresi mencatat nol pelanggaran. Raw holdout v1 dan payload holdout v2 tidak dibuka. Kebijakan beku lama tidak diubah; otorisasi nyata berasal dari manifest enrollment terpisah.

## Handoff tahap 9

Rencana tahap 9 siap untuk 2469 pertandingan development (2076 train dan 393 validation sebelum pemeriksaan kelayakan fitur), dengan 3,066,136 baris event. Sebanyak 66 anggota development tidak masuk rencana payload karena row group bersama menghalangi pembacaan lengkap tanpa menyentuh identitas yang dilindungi. Alasan ini dibekukan berdasarkan identitas sebelum evaluasi. Sebanyak 448 anggota metadata holdout tetap tersegel; jumlah eligible holdout belum dievaluasi.

Gunakan batch 5.000 baris, part fitur 128 pertandingan, satu worker berat, dan limiter 12 GB yang sama. Margin memori pada profil tidak memerlukan pembesaran batch. Adapter mendukung scope `stage9_development`, dan pipeline memverifikasi descriptor sumber serta enrollment sebelum membaca payload. Pengukuran ini mendukung kelanjutan ke pembesaran development; penggunaan memori dan kualitas tetap diperiksa pada tahap 9.

Kolom queueId/mapId/gameMode tidak tersedia pada sumber yang diperiksa. Keterbatasan verifikasi populasi tetap dilaporkan; nilainya tidak dikarang dan tidak diklaim terverifikasi per pertandingan. Hasil tetap merupakan ekspansi historis dataset, bukan pengujian prospektif setelah v1.

## Bukti dan pengulangan

- Status penyelesaian: `data/manifests/v2/stage-8-completion-audited.json`.
- Enrollment aktif: `data/manifests/v2/enrollments/historical-asia-v2.json` dan sidecar SHA-256.
- Profil, supervisor, checkpoint, model baseline, dan resource samples: `artifacts/training-v2/stages-1-8-real-profile-9070a0f56ae8423eab620c36ef7ea81e`.
- Rencana tahap 9: `artifacts/training-v2/stages-1-8-real-profile-9070a0f56ae8423eab620c36ef7ea81e/stage9-plan.json`.
- Regresi: `artifacts/training-v2/stages-1-8-regression-1620862e2d79416db9b64306c74761a9`.
- Pemeriksaan protokol: `artifacts/training-v2/protocol-tests-163f40c5f1fa439da96b77f582989316/protocol-tests.json`.
- Pemeriksaan memori: `artifacts/training-v2/memory-tests-ec5ec24cff104cd59a22fb68755f18c5/memory-tests.json`.

Untuk mengulang profil, gunakan output baru:

```powershell
$profileOutput = Join-Path $PWD ('artifacts/training-v2/stage8-'+[guid]::NewGuid().ToString('N'))
& .\scripts\run_training_v2_stage8.ps1 -EnrollmentManifest data/manifests/v2/enrollments/historical-asia-v2.json -OutputDirectory $profileOutput
```

Laporan ini menggantikan status terblokir pada laporan percobaan sebelumnya. Bukti historis sebelumnya tetap dipertahankan.
