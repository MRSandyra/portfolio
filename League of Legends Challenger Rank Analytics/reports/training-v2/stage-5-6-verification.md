# Tahap 5 dan 6 selesai: implementasi dan verifikasi sintetis

Tanggal: 12 Desember 2026 (WIB)

`.venv` sudah dapat menjalankan Python 3.12.16 beserta dependensi project. Tahap 5 dan 6 selesai untuk implementasi pipeline dan verifikasi dengan fixture sintetis. Streaming, penyimpanan Parquet, kualitas fitur, penghentian proses, dan pemulihan sudah dijalankan. Data pertandingan nyata, profiling pada development nyata, dan training belum dilakukan.

Catatan ini menggantikan status terhambat pada percobaan sebelumnya. Laporan dan manifest lama dipertahankan sebagai bukti historis; status terbaru berada di `data/manifests/v2/stage-5-6-verification.json`. Label preregistrasi dalam kontrak beku tetap dipertahankan; bukti implementasi dicatat terpisah tanpa mengubah kontrak.

## Hasil yang terverifikasi

| Pemeriksaan | Hasil |
| --- | --- |
| Pengujian Python v2 | 67 lulus |
| Regresi acquisition, cutoff, kontrak, kualitas, cohort policy, final results | 32 lulus |
| Crash/resume | 7 titik transaksi diuji dengan exception dan 7 dengan `os._exit(71)` tanpa cleanup Python; seluruh hasil setelah resume sama dengan run rujukan |
| Pipeline melalui supervisor Windows | Selesai normal dengan limiter terpasang sebelum worker; exit code 0 |
| Resume melalui supervisor baru | Selesai normal; checksum bagian fitur dan seluruh jumlah tetap sama |
| Katalog output | SQLite integrity check `ok`; membership output sama dengan membership input, tanpa ID ganda |
| File v1 terlacak | 81 checksum tetap sama |
| Ikatan manifest dan artefak beku v1 | 11 ikatan dan 8 artefak tetap sama |
| Freeze v2 | 11 ikatan tetap valid |

Pengujian mencakup angka rujukan kecil, event lintas batch/interleaved, duplicate/conflicting event, snapshot masa depan/stale, gold tidak sah, statistik null, pertandingan pendek, tower/inhibitor, ownership ambigu, checkpoint JSON tertinggal, bagian orphan/rusak, perubahan identitas sumber, replay Parquet, serta penolakan sumber sebelum loader. Roundtrip Parquet juga diuji pada baris eligible yang mempunyai fitur null dan pertandingan tidak lengkap; jumlah valid/eksklusi serta katalog missing feature cocok.

Percobaan awal menemukan tiga error setup karena folder temporer default pytest tidak dapat diakses. Pengujian akhir menggunakan folder temp/cache baru dalam output project dan seluruhnya lulus. Tidak ada perubahan izin sistem atau instalasi ulang dependency pada pelaksanaan ini.

## Output pipeline sintetis

| Ukuran | Jumlah |
| --- | ---: |
| Event dibaca | 96 |
| Event unik | 96 |
| Duplikat/konflik | 0 / 0 |
| Pertandingan ditemukan dan ditulis | 12 / 12 |
| Pertandingan pending/tidak valid | 0 / 0 |
| Eligible 10 menit | 12 |
| Eligible 20 menit | 12 |
| Bagian Parquet committed | 1 |

Sumber adalah fixture terdaftar `data/sample/events.jsonl`, bukan data pertandingan baru. Semua ID output diverifikasi terhadap SQLite, schema memuat 14 fitur untuk model 10 menit dan 28 untuk model 20 menit, serta provenance snapshot memenuhi cutoff dan lag 30 detik. Label fixture hanya untuk pemeriksaan teknis, bukan evaluasi performa model.

Checksum bagian fitur `part-000000.parquet`:

```text
31605175bac79b1711e4c2bb3e7fef8b4c90ef6507a1dd5868e9047e9eeeeee8
```

## Memori pada run pipeline

| Pengaturan/pengukuran | Byte desimal |
| --- | ---: |
| Anggaran total | 12.000.000.000 |
| Batas commit worker dan proses anak efektif | 10.999.996.416 |
| Cadangan supervisor | 1.000.000.000 |
| Private memory worker terbesar yang tersampel | 165.441.536 |
| Total private worker + supervisor terbesar yang tersampel | 251.047.936 |
| Total working set worker + supervisor terbesar yang tersampel | 454.889.472 |

Run pipeline selesai sekitar 2,27 detik. Pengukuran working set sekitar 455 MB berasal dari 12 pertandingan sintetis dengan sampling 200 ms. Angka itu tidak memprediksi penggunaan memori pada data nyata atau training. Shared pages dapat dihitung berulang dalam penjumlahan working set; batas OS mengukur committed memory. Cadangan supervisor dipantau tanpa batas OS terpisah. Profiling development nyata tetap pekerjaan tahap 8.

Supervisor baru untuk resume juga selesai, dengan total working set tersampel sekitar 442 MB. Pada kedua run tidak ada proses worker tersisa. Pemeriksaan resource generik tetap memisahkan bukti worker: status checkpoint/resume pipeline ditunjukkan oleh hasil pytest, audit output, dan verifikasi resume, bukan oleh flag checkpoint generik pada supervisor.

## Implementasi dan batas cakupan

Kode berada di `src/lol_analytics/training_v2/`. Reader memproyeksikan 67 kolom dengan batch default 5.000 event, maksimum 10.000. SQLite menyimpan state dan deduplikasi di disk dengan WAL, synchronous FULL, dan cache 32 MiB. GAME_END tidak diperlakukan sebagai watermark; ekstraksi dilakukan sesudah EOF. Bagian fitur default 256 match, maksimum 512.

SQLite beserta WAL jika masih aktif adalah checkpoint yang berwenang. Ekspor JSON dapat dibangun ulang. Bagian Parquet divalidasi dan diberi checksum sebelum rename, lalu katalog dan ID processed di-commit dalam transaksi. Resume memisahkan orphan dan menolak perubahan sumber, protokol, implementasi, atau bagian committed. JSONL memakai byte offset; Parquet dapat mengulang prefix hingga posisi yang tersimpan.

Pengujian proses keluar mendadak membuktikan pemulihan pada titik transaksi yang ditentukan. Kehilangan daya fisik dan seluruh perilaku filesystem tidak disimulasikan; bagian committed yang hilang atau berubah tetap ditolak. Jangan menyalin hanya database utama ketika WAL masih aktif.

Runner publik masih menerima fixture yang terdaftar saja. Belum ada cohort nyata yang diterima. Model v1, kontrak beku, dan kebijakan post-release tetap dipertahankan; raw holdout v1 tidak dibuka dan model tidak dideserialisasi atau dilatih ulang. Tahap 7 belum dinyatakan selesai secara menyeluruh; akuisisi, profiling, dan training tahap berikutnya masih mengikuti acuan.

## Bukti tersimpan

- `artifacts/training-v2/python-tests-final-cdd49aaf2f8f4d68a692fd92551274e5/junit.xml` — 67 pemeriksaan v2.
- `artifacts/training-v2/regression-tests-a02a5663ff46444399158e064824c3f9/junit.xml` — 32 pemeriksaan regresi.
- `artifacts/training-v2/pipeline-verified-dd4c431a312343be8768996ef7d99667/` — supervisor, log resource, database, checkpoint, laporan kualitas, dan Parquet.
- `artifacts/training-v2/pipeline-resume-verified-2ba6c47758704e1b8a32c0a25c67be56/` — supervisor resume dan `resume-verification.json`.
- `artifacts/training-v2/stage-5-6-acceptance-f92e7612b2b446db916d1cb2ce312fd6/` — runtime, audit output, dan pemeriksaan integritas.

Checksum kode, bagian fitur, dan bukti pemeriksaan diikat pada manifest verifikasi terbaru.

## Mengulang pemeriksaan

Dari root project di PowerShell, buat lokasi output baru agar tidak memakai direktori temp/cache lama:

```powershell
$checks = Join-Path $PWD ('artifacts/training-v2/checks-'+[guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $checks | Out-Null
& .\.venv\Scripts\python.exe -m pytest tests/test_training_v2_features.py tests/test_training_v2_streaming.py -q --basetemp (Join-Path $checks 'tmp') -o ('cache_dir='+(Join-Path $checks 'cache')) --junitxml (Join-Path $checks 'junit.xml')

$run = Join-Path $PWD ('artifacts/training-v2/pipeline-'+[guid]::NewGuid().ToString('N'))
& .\scripts\run_training_v2_fixture.ps1 -OutputDirectory $run
$resume = Join-Path $PWD ('artifacts/training-v2/resume-'+[guid]::NewGuid().ToString('N'))
& .\scripts\run_training_v2_fixture.ps1 -OutputDirectory $resume -ResumePipelineDirectory (Join-Path $run 'worker/pipeline')
```

Rebuild `.venv` tidak diperlukan pada pelaksanaan ini karena interpreter yang ada sudah berfungsi. Tidak ada dependency atau kebijakan keamanan permanen yang diubah.
