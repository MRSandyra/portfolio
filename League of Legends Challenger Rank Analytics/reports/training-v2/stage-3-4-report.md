# Hasil tahap 3 dan 4 — training v2 dengan anggaran 12 GB

Tanggal: 12 Desember 2026 (WIB)

Aturan eksperimen telah dibekukan dan supervisor memori Windows telah diimplementasikan serta diuji dengan worker sintetis. Belum ada pertandingan nyata yang didaftarkan sebagai cohort v2, event yang diunduh, atau model yang dilatih. Penetapan membership dan batas waktu split nyata masih menunggu bukti sumber.

## Tahap 3: protokol yang dibekukan

| Keputusan | Aturan |
| --- | --- |
| Lingkup | Ekspansi historis dengan matchId yang belum digunakan v1; belum ada klaim jendela prospektif sesudah seluruh periode v1 |
| Populasi | Ranked Solo/Duo Summoner's Rift, queue 420, map 11; sumber melalui pemain Challenger tidak berarti seluruh peserta selalu Challenger |
| Target dan horizon | Kemenangan Team 100; model 10 menit memakai 14 fitur, model 20 menit memakai 28 fitur |
| Urutan dan split | Metadata `gameStartTimestamp` UTC, lalu matchId; rasio awal train/validation/holdout 70/15/15 |
| Timestamp sama | Seluruh ID pada timestamp boundary masuk partisi yang lebih akhir; proporsi aktual bisa berbeda dari rasio awal |
| Minimum eligible per horizon | Train 200, validation 50, holdout 50; partisi yang dinilai harus memuat kedua kelas |
| Model awal | Median imputation, StandardScaler, Logistic Regression; statistik preprocessing dipelajari pada train terkait saja |
| Kandidat | C = 0,01; 0,1; 1. Solver lbfgs, maksimum 2.000 iterasi |
| Pemilihan | Log loss validation terkecil; pemecah seri: Brier, ROC-AUC, lalu regularisasi lebih kuat |
| Refit | Setelah seleksi, fit ulang preprocessing dan model terpilih pada train + validation sebelum holdout baru |
| Alternatif incremental | SGD log loss hanya sesudah kegagalan/prediksi kegagalan memori terdokumentasi; grid dan aturan early stopping sudah ditetapkan |
| Evaluasi akhir | Holdout baru sekali, ledger sebelum pembacaan; tidak dipakai untuk tuning |

Kontrak v2 mempertahankan nilai statistik yang hilang sebagai null, menghitung tower hanya dari `TOWER_BUILDING`, mempertahankan ketidakpastian pemilik objective, dan mensyaratkan snapshot paling lama 30 detik sebelum cutoff. Ambang 30 detik merupakan hipotesis rekayasa awal. Implementasi ekstraktor dan pengujian kebenaran fitur merupakan pekerjaan tahap 6.

Empat konfigurasi terikat SHA-256 dalam `data/manifests/v2/protocol-freeze.json`:

- `data/manifests/v2/experiment-protocol.json`
- `data/manifests/v2/source-admission-policy.json`
- `data/manifests/v2/memory-budget.json`
- `data/contracts/model-input-v2.json`

Tujuh ikatan bukti tambahan memverifikasi inventaris sumber/baseline dan kebijakan v1. Pembacaan bundle memeriksa hash sebelum melanjutkan. Konfigurasi beku tidak boleh diubah diam-diam setelah eksperimen.

Sumber event dan companion masih kandidat dengan revision yang dikunci. Semua cohort development, diagnostik, dan holdout v1 tetap dikecualikan. `enrolled_real_cohorts` kosong; fungsi penerimaan data nyata sengaja menolak sebelum worker dimulai. Pendaftaran selanjutnya memerlukan manifest baru dengan daftar ID yang terbukti terpisah, cakupan event, dan membership split. Menyalakan flag pada kebijakan beku bukan mekanisme pendaftaran yang sah.

## Tahap 4: pembatas memori

| Pengaturan default | Nilai |
| --- | --- |
| Anggaran total | 12.000.000.000 byte = 12 GB desimal |
| Batas commit worker beserta seluruh proses anak | Permintaan 11.000.000.000 byte; efektif 10.999.996.416 byte sesudah pembulatan turun ke halaman Windows |
| Cadangan supervisor | 1.000.000.000 byte; dipantau, tanpa batas OS terpisah pada proses executor bersama |
| Target normal | Di bawah 8 GB |
| Sinyal pengurangan batch | Pada 10 GB |
| Sinyal checkpoint dan berhenti | Pada 11 GB, atau private memory supervisor mencapai 90% cadangannya |
| Interval pemantauan | 200 ms |
| Tenggang checkpoint | 15 detik; setelah itu job dihentikan jika belum selesai |
| Konkurensi | Satu supervisor berat per project dalam sesi Windows yang sama |
| Thread numerik | OMP, OpenBLAS, MKL, NumExpr masing-masing 1 |

`scripts/windows/V2MemoryJob.cs` membuat proses dalam keadaan suspended, memasukkannya ke Job Object, memverifikasi pemasangan batas dan keanggotaan, lalu menjalankannya. Kegagalan pemasangan menghentikan proses sebelum kerja dimulai. Proses anak berbagi satu batas; breakaway tidak diaktifkan. Penutupan handle job menghentikan proses tersisa.

`scripts/TrainingV2.Memory.psm1` mengelola job, pengunci run, pemantauan, serta sinyal `reduce_batch` dan `checkpoint_and_stop`. Beban untuk sinyal adalah nilai terbesar dari total private bytes dan total working set worker + supervisor. Penjumlahan working set dapat menghitung shared pages lebih dari sekali, sehingga sinyal dapat muncul lebih dini. Pengukuran ini juga bukan peak historis atomik.

Batas OS berlaku pada committed memory job. RAM fisik, shared pages, file mapping, dan cache OS merupakan pengukuran berbeda. Karena cadangan supervisor hanya dipantau, implementasi ini tidak menjanjikan batas OS keras sebesar 12 GB untuk seluruh RAM fisik komputer. Log mencatat private/commit dan working set secara terpisah agar tahap profiling berikutnya dapat menilai perilaku pipeline sebenarnya.

Saat stress test, counter kernel `PeakJobMemoryUsed` pernah melampaui batas ketika Windows menolak alokasi. Counter itu disimpan sebagai `kernel_peak_job_memory_bytes`; ia tidak dipakai sebagai bukti bahwa alokasi tersebut berhasil. Bukti penegakan batas mencakup readback konfigurasi native, pemasangan sebelum resume, penolakan VirtualAlloc, serta private commit sebelum/sesudah percobaan yang ditolak.

Checkpoint pada fixture hanya membuktikan pengiriman sinyal dan penghentian kooperatif. Resume streaming dan transaksi checkpoint pipeline nyata belum diimplementasikan; itu tahap 5.

## Verifikasi

| Pemeriksaan | Hasil |
| --- | --- |
| Protokol, splitter metadata, sumber terlindungi, freeze idempotent | 16 lulus |
| Job Object, batas gabungan parent/child, penolakan alokasi, kontrol kooperatif, forced stop, orphan cleanup, pengunci run, penolakan input tidak sah | 37 lulus |
| Parser PowerShell | 7 file, 0 error |
| File v1 terlacak | 81 checksum tetap sama |
| Ikatan manifest v1 | 11 tetap sama |
| Artefak model/bundle/prediksi/laporan beku v1 | 8 checksum tetap sama; model tidak dideserialisasi |
| Ikatan freeze v2 | 11 terverifikasi |

Default job 11 GB berhasil dipasang dan dibaca kembali tanpa mengalokasikan seluruh anggaran. Stress test menggunakan job 384 MiB (402.653.184 byte). Private memory gabungan worker terbesar yang tersampel pada run akhir adalah 349.360.128 byte. Tes tidak melakukan alokasi 12 GB atau training sebenarnya.

Bukti lengkap lokal:

- `data/manifests/v2/stage-3-4-status.json` — status, nama pemeriksaan, checksum kode, dan checksum hasil tes.
- `artifacts/training-v2/protocol-tests-c06d18705d5543958c2888aa4ecb0550/protocol-tests.json`
- `artifacts/training-v2/memory-tests-0c3aafcd6b244e4c8042edd4609da23a/memory-tests.json`

Setiap run supervisor menghasilkan `resource-samples.jsonl`, `control.json` bila ada sinyal, dan `run-summary.json`. Hasil sintetis berada di subdirektori `worker/`. Folder run baru wajib digunakan; supervisor menolak output yang sudah ada. Argumen dan nilai environment worker tidak ditulis ke log.

Untuk mengulang pengujian dari root project pada PowerShell 7 Windows x64:

```powershell
& .\tests\test_training_v2_protocol.ps1
& .\tests\test_training_v2_memory.ps1
```

Entrypoint supervisor adalah `scripts/invoke_training_v2_memory.ps1`; konsumen module memakai `Invoke-V2MemorySupervisor`. Status `completed` hanya menyatakan worker selesai normal. Pemanggil harus memeriksa status dan bukti worker; checkpoint diminta atau worker keluar tidak berarti model selesai dilatih. Jalur `real_pipeline` saat ini menolak seluruh cohort nyata yang belum terdaftar.

## Pekerjaan berikutnya

Tahap 5–12 belum dikerjakan. Tahap 5 membangun streaming dan checkpoint transaksi, lalu tahap 6 ekstraktor fitur sesuai kontrak beku. Sebelum memproses data nyata, tetap diperlukan daftar ID sumber yang sah dan terpisah dari v1 serta penyelesaian kendala lingkungan: Python .venv ditolak saat startup dan HTTPS dari shell ditolak. Dependensi, izin sistem, raw holdout v1, dan perubahan README pengguna pada direktori induk tidak diubah.

Referensi mekanisme Windows: [Job Object limits](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_basic_limit_information), [extended limits](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_extended_limit_information), dan [private commit counter](https://learn.microsoft.com/en-us/windows/win32/api/psapi/ns-psapi-process_memory_counters_ex). Hasil penegakan pada mesin ini berasal dari tes native yang tercatat di atas.
