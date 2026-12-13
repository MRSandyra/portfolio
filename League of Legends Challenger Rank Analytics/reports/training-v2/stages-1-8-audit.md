# Audit penerimaan tahap 1–8

Waktu: 12-12-2026 16:22 WIB.

Seluruh tahap 1–8 lulus audit operasional dan verifikasi ulang pada kode saat ini. Tahap 9 siap dimulai; belum dijalankan. Status ini berlaku pada lingkup sumber Asia yang telah didaftarkan dari dataset Hugging Face yang sama. Istilah lulus berarti memenuhi pemeriksaan yang dicatat, bukan jaminan bahwa software atau data bebas dari seluruh kemungkinan keterbatasan.

| Tahap | Status | Bukti penerimaan saat ini |
| --- | --- | --- |
| 1 | Lulus | 89 v1 checksums, runtime imports and lock validation |
| 2 | Lulus | Pinned Hub/tree/cache and independently recomputed identity coverage for enrolled Asia source |
| 3 | Lulus | 11 immutable protocol/contract bindings, exact metadata memberships, temporal boundaries and operation guards |
| 4 | Lulus | Native memory tests plus real profile limit installed before worker start |
| 5 | Lulus | Transactional crash/resume tests and fresh supervised fixture run/resume |
| 6 | Lulus | Feature-oracle/eligibility tests, null/freshness/ownership checks, and 450-match real extraction |
| 7 | Lulus | Entire current regression suite with zero I/O violations and fingerprints matching profile code |
| 8 | Lulus | Real 450-match development profile, two fixed baselines, complete accounting and sealed holdouts |

## Perbaikan hasil audit

- Checkpoint kini membedakan sumber nyata dan fixture sintetis sesuai identitas sumber.
- Enrollment dihitung ulang dari metadata companion beku dan seluruh identitas pada cache sumber ber-checksum; perubahan membership, cakupan, plan atau C baseline ditolak.
- Akses cache/sidecar dan audit I/O memeriksa path yang sudah diresolusikan, termasuk alias menuju lokasi raw yang dilindungi.
- Hitungan event, valid/invalid dan kelayakan kedua horizon harus konsisten.
- Hasil pytest, pemeriksaan PowerShell, dan profiling terikat ke checksum kode yang benar-benar dipakai; perubahan kode membatalkan penerimaan bukti lama.

Seluruh 206 uji Python, 17 pemeriksaan protokol, dan 49 pemeriksaan memori lulus (272 pemeriksaan). Seluruh 89 checksum file/artefak v1 dan 11 ikatan protokol tetap valid. Sebelas dependensi diperiksa terhadap uv.lock dan benar-benar diimpor. Run dan resume fixture baru selesai di bawah supervisor Windows; SQLite integrity check lulus.

Indeks sumber terverifikasi ulang pada 95 shard, 3,879,978 baris metadata identitas, dan 738,744,197 byte cache. Pada pemeriksaan ini hanya kolom matchId dan gameStartTimestamp yang didekode; timestamp dicocokkan dengan companion beku dan payload holdout tidak dibuka. Manifest enrollment dan pembagian waktu awal dipertahankan. Profil nyata terbaru memproses 450 pertandingan, mempertahankan eksklusi kualitas, dan melatih baseline C=1 pada train yang eligible saja. Tidak ada tuning atau evaluasi ulang holdout v1.

## Batas yang tetap dinyatakan

- Exact queueId/mapId/gameMode cannot be independently verified where missing in this unchanged source; no values are fabricated
- Acceptance covers the enrolled Asia source; other candidate regions are not claimed to be enrolled
- Memory samples are not an atomic historical peak or a hard cap on all physical RAM; the native worker commit limit and supervisor reserve are verified
- Tests include transaction-boundary process exits; physical power loss and every possible filesystem/OS failure were not simulated

## Bukti utama

- Detail audit baru: `artifacts/training-v2/stages-1-8-acceptance-b3a3376c60db44cd88abc540f511c139/audit-details.json`.
- Penyelesaian tahap 8 yang telah diaudit: `data/manifests/v2/stage-8-completion-audited.json`.
- Run fixture: `artifacts/training-v2/stages-1-8-fixture-a66789c02ee24d3988fa7e803837fdd9`.
- Supervisor resume fixture: `artifacts/training-v2/stages-1-8-resume-bd1acbfe732c4af6b27d343394236098`.
- Enrollment aktif: `data/manifests/v2/enrollments/historical-asia-v2.json`.

Laporan awal yang menyebut blocked/pending tetap merupakan catatan historis. Bukti historis kode lama tidak dipaksakan cocok dengan kode yang telah berkembang; penerimaan saat ini memakai checksum kode dan hasil tes terbaru. Manifest dan konfigurasi ilmiah beku tetap tidak diubah. Audit ini tidak memasang dependensi atau mengubah kebijakan keamanan sistem.
