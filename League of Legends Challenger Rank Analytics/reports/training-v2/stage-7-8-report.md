# Tahap 7 selesai; tahap 8 terhambat pada preflight

Tanggal: 12 Desember 2026 (WIB)

Audit menyeluruh tahap 7 selesai. Seluruh 186 pengujian Python, 16 pemeriksaan protokol, dan 49 pemeriksaan memori lulus. Totalnya 251 pemeriksaan. Tahap 8 belum menjalankan profiling development nyata: koneksi HTTPS worker ke Hugging Face ditolak, cohort nyata belum didaftarkan, serta verifier penerimaan sumber dan adapter event Hugging Face belum diintegrasikan.

## Tahap 7: hasil audit

| Pemeriksaan | Hasil |
| --- | --- |
| Seluruh suite pytest dalam project | 186 lulus, exit code 0 |
| Protokol, kontrak 10/20 menit, pembagian temporal, dan guard cohort | 16 lulus |
| Native Job Object, parent/child, cleanup, concurrency, dan pembatasan worker audit | 49 lulus |
| Instrumen I/O pada proses pytest utama | 3.432 pemeriksaan baca, 2.889 pemeriksaan tulis, 0 pelanggaran tercatat |
| Integritas file v1 | 81 checksum file terlacak tetap sama |
| Integritas manifest/artefak v1 | 11 ikatan manifest dan 8 artefak beku tetap sama |
| Ikatan freeze v2 | 11 tetap valid |
| Parser PowerShell | 5 file, 0 error |

Audit menjalankan seluruh pengujian yang tersedia, termasuk angka fitur rujukan, event lintas batch/interleaved, pertandingan tidak lengkap, duplikasi/konflik, cutoff/freshness, null, game pendek, tower/inhibitor, ownership ambigu, Parquet, checkpoint tertinggal, bagian orphan/rusak, serta pemulihan setelah exception dan proses keluar mendadak. Regresi v1 mencakup kebijakan cohort, penolakan tuning setelah release, inference, model, kalibrasi, validasi, dan audit hasil final. Pengujian model dan simulasi release memakai fixture serta output sementara; tidak ada training data nyata atau release ulang holdout v1.

Worker audit diluncurkan melalui supervisor Windows. Batas commit worker dan proses anak dipasang serta diverifikasi sebelum resume. Semua proses worker sudah berakhir pada akhir audit.

| Resource pada audit sintetis | Nilai |
| --- | ---: |
| Anggaran total | 12.000.000.000 byte |
| Batas commit efektif worker/proses anak | 10.999.996.416 byte |
| Cadangan supervisor | 1.000.000.000 byte |
| Total private memory terbesar yang tersampel | 448.884.736 byte |
| Total working set terbesar yang tersampel | 682.622.976 byte |
| Durasi supervisor | Sekitar 37 detik |
| Worker aktif saat selesai | 0 |

Angka sekitar 683 MB working set berasal dari pengujian sintetis. Penjumlahan shared pages dapat menghitung halaman yang sama berulang dan sampling bukan peak historis atomik. Pengukuran ini belum merupakan profiling 200–500 pertandingan development nyata pada tahap 8.

Instrumen tambahan ada pada `src/lol_analytics/training_v2/auditing.py`. Ia memantau event audit CPython, melindungi perubahan path v1, dan membungkus reader pandas/Arrow yang umum dipakai. Pembungkus baru ini juga diuji memakai path sintetis tanpa membuka raw v1. Cakupannya adalah proses pytest utama; ia bukan sandbox OS dan tidak mengamati seluruh akses native atau hook proses anak. Proses anak dalam tes menjalankan kode sintetis yang tetap dan tetap berada dalam Job Object. Guard otorisasi pipeline serta pemeriksaan checksum tetap menjadi syarat terpisah.

Sifat instrumen tersebut sesuai batas [audit hooks Python](https://docs.python.org/3.12/library/sys.html#sys.addaudithook): fasilitas observasi dalam interpreter tidak menggantikan isolasi sistem operasi.

## Tahap 8: preflight nyata

Preflight memakai revision metadata companion yang sudah dicatat dalam kebijakan sumber:

```text
gptilt/lol-basic-matches-challenger-10k
af4114853dee536a25dc731b6e7ec1336db13196
```

Permintaan hanya menuju API metadata repository, tanpa meminta event, label, atau shard Parquet. Worker menghasilkan:

```text
URLError: <urlopen error [WinError 10013]
An attempt was made to access a socket in a way forbidden by its access permissions>
```

| Syarat tahap 8 | Status |
| --- | --- |
| Interpreter dan dependensi | Berfungsi |
| Audit fixture dan limiter | Lulus |
| Ruang disk bebas saat preflight | Sekitar 562,26 GB desimal |
| HTTPS worker ke metadata Hugging Face | Ditolak dengan WinError 10013 |
| Cohort nyata dan allowlist ID exact | 0 cohort terdaftar |
| Verifier enrollment dan adapter event nyata | Belum diintegrasikan |
| Pertandingan development nyata yang diprofilkan | 0 |
| Training baseline pada development nyata | Belum dijalankan |

Kebijakan sumber beku tetap menolak data nyata. Pengujian baru membuktikan bahwa probe jaringan yang berhasil sekalipun tidak otomatis mengotorisasi cohort atau profiling. Angka kandidat 6.992 dari audit sebelumnya masih bersifat aritmetika kondisional, bukan allowlist pertandingan baru yang diterima.

Manifest v1 yang ditinjau berisi jumlah dan periode cohort, bukan daftar ID baru v2 yang sudah didaftarkan. Bukti pemisahan ID harus diselesaikan melalui metadata/artefak yang diizinkan dan dibekukan dalam manifest enrollment baru, tanpa membuka ulang raw holdout v1. Konfigurasi beku tidak boleh diaktifkan dengan sekadar mengganti flag.

Urutan pekerjaan untuk menuntaskan tahap 8:

1. Pulihkan akses HTTPS dari worker Python ke Hugging Face.
2. Verifikasi metadata, membership individual, cakupan event, dan pemisahan seluruh ID v1 yang dikecualikan; bekukan allowlist serta split temporal tanpa outcome.
3. Integrasikan verifier enrollment dan adapter event yang hanya membuka sumber yang sudah diterima; uji penolakan sumber sebelum parsing.
4. Di bawah limiter, proses 200–500 pertandingan development yang sah. Ukur pembacaan, state, ekstraksi, penulisan, preprocessing, satu baseline, throughput, waktu, dan disk.
5. Sesuaikan batch berdasarkan pengukuran dan verifikasi ulang kualitas sebelum pembesaran tahap 9.

Tidak ada streaming event Hugging Face, profiling data nyata, atau training nyata pada pelaksanaan ini. Tahap 8 tetap berstatus terhambat; tahap 9–12 belum dimulai.

## Artefak dan pengulangan

- `data/manifests/v2/stage-7-8-status.json` — status terbaru dan checksum kode/bukti.
- `artifacts/training-v2/stage7-audit-56f0d1334f724ee88ce3b18c1ae41e1f/` — supervisor, resource samples, log pytest, JUnit, audit I/O, dan integritas.
- `artifacts/training-v2/protocol-tests-e139fcab33fe41be951a0cef09f6ada6/protocol-tests.json` — 16 pemeriksaan protokol.
- `artifacts/training-v2/memory-tests-1811c44444de440b9c6738ab8e0715c8/memory-tests.json` — 49 pemeriksaan memori.
- `artifacts/training-v2/stage8-preflight-b5c3fb8fdb1644d78aab3a65c0113702/preflight.json` — bukti kendala tahap 8.

Dari root project di PowerShell:

```powershell
$audit = Join-Path $PWD ('artifacts/training-v2/stage7-'+[guid]::NewGuid().ToString('N'))
& .\scripts\run_training_v2_audit.ps1 -OutputDirectory $audit
& .\tests\test_training_v2_protocol.ps1
& .\tests\test_training_v2_memory.ps1

$preflight = Join-Path $PWD ('artifacts/training-v2/stage8-'+[guid]::NewGuid().ToString('N'))
& .\.venv\Scripts\python.exe scripts/preflight_training_v2_stage8.py --output $preflight
```

Periksa `status` pada laporan preflight: selesai menjalankan pemeriksaan bukan berarti profiling diizinkan. Folder audit/preflight harus baru. Tidak ada dependency, ACL, atau kebijakan keamanan permanen yang diubah.
