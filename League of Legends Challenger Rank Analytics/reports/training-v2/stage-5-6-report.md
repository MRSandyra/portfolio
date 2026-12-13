# Tahap 5–6: kode tersedia, verifikasi Python terhambat

Tanggal: 12 Desember 2026 (WIB)

Implementasi streaming, checkpoint transaksi, dan ekstraksi fitur v2 sudah ditulis. Tahap 5 dan 6 **belum dinyatakan selesai**: interpreter Python tidak dapat dimulai, sehingga pengujian Python, roundtrip Parquet, dan kesetaraan crash/resume belum terbukti pada mesin ini. Tidak ada data nyata yang diproses atau model yang dilatih.

## Implementasi tahap 5

Kode baru berada di `src/lol_analytics/training_v2/`. Jalur ini terpisah dari seluruh fungsi v1.

| Bagian | Perilaku yang diimplementasikan |
| --- | --- |
| Otorisasi sumber | Periksa 11 ikatan freeze; hanya fixture `data/sample/events.jsonl` dengan checksum terdaftar yang dapat masuk runner publik. Cohort v1 dan sumber nyata yang belum terdaftar ditolak sebelum reader dimulai |
| Pembaca | Proyeksi 67 kolom; JSONL memakai byte offset, adapter Parquet memakai projected batches dan replay prefix deterministik |
| Batch | Default 5.000 event, maksimum 10.000. Sinyal pengurangan batch diterapkan sekali per run |
| Batas record | JSONL mentah maksimum 4 MiB per baris; hasil proyeksi maksimum 128 KiB sebelum masuk batch. Decoder Parquet tetap memerlukan pengawasan native dan profiling |
| State | SQLite di disk, cache 32 MiB, temporary storage FILE, WAL dan synchronous FULL |
| Pertandingan interleaved | Event semua ID disimpan di disk dan diurutkan per pertandingan ketika diekstrak. Tidak menampung seluruh pertandingan selesai di RAM |
| GAME_END | Bukan watermark urutan stream. Ekstraksi baru dimulai setelah EOF agar event yang datang belakangan tidak hilang |
| Deduplikasi | ID event per match di SQLite; payload identik dihitung duplikat. Konflik payload atau ID event hilang/tidak sah membuat pertandingan tidak layak |
| Bagian fitur | Default 256 pertandingan per bagian, maksimum 512; schema Arrow eksplisit, nullable, dan stabil |
| Kontrol resource | Runner PowerShell memasang Job Object sebelum worker; worker Python membaca sinyal pengurangan batch atau checkpoint dan berhenti |

Checkpoint yang berwenang adalah `state.sqlite` beserta WAL yang dikelola SQLite bila masih ada. Tabel menyimpan identitas revision/checksum sumber dan protokol, checksum implementasi, posisi reader, event yang belum selesai diproses, ID yang sudah ditulis, katalog bagian committed, serta checksum bagian tersebut. Ekspor `checkpoint.json` dapat tertinggal saat crash dan dibangun ulang dari database.

Urutan commit bagian: tulis Parquet sementara → validasi schema/jumlah/provenance → flush dan checksum → rename ke nama final → transaksi katalog dan ID processed → ekspor checkpoint. File sementara atau final yang belum tercantum dalam katalog dipindah ke `orphaned/` saat resume. Pembaca berikutnya wajib mengikuti katalog, bukan mengambil seluruh file lewat glob.

Resume menolak perubahan sumber, protokol, kode, atau bagian committed. Untuk Parquet, prefix dapat dibaca ulang hingga posisi tersimpan; belum ada janji resume instan. Ketahanan terhadap kehilangan daya juga bergantung pada filesystem: bagian committed yang hilang atau berubah menyebabkan kegagalan tertutup. Jangan menyalin hanya file SQLite utama ketika WAL masih aktif.

## Implementasi tahap 6

`features.py` mengonsumsi iterator satu pertandingan tanpa menyimpan riwayat event. Definisi mengikuti kontrak beku; kontrak itu tidak diedit.

- Model 10 menit mempunyai 14 fitur; model 20 menit mempunyai 28 fitur, termasuk titik 10 menit.
- Snapshot setelah cutoff tidak digunakan. Timestamp aktual dan lag disimpan; lag maksimum 30 detik. Statistik pada timestamp sama yang bertentangan menolak titik tersebut.
- Seluruh sepuluh nilai gold harus numerik, finite, dan nonnegatif. Statistik lain yang hilang/tidak sah menghasilkan null dan dicatat, bukan diubah menjadi nol.
- CS menggabungkan lane dan jungle minions. Tower hanya `TOWER_BUILDING`; sisi struktur yang dihancurkan dibalik untuk memberi kredit tim penyerang.
- Sinyal kepemilikan yang bertentangan atau tidak diketahui menghasilkan fitur objective null. First objective yang bersamaan pada sisi berbeda tetap ambigu.
- Durasi berasal dari GAME_END. Pemenang, metadata, timestamp, kelengkapan, serta jumlah GAME_END diperiksa. Pertandingan pendek dikecualikan dari horizon yang belum tercapai.
- Setiap match tetap mempunyai baris audit. Baris yang tidak layak mempunyai flag/reason dan fitur horizon terkait null; ia tidak otomatis menjadi sampel training.
- Laporan kualitas memisahkan jumlah masuk, duplikat, konflik, match tertulis/pending, valid/tidak valid, eligible/eksklusi tiap horizon, missing feature, dan alasan kualitas. Satu match dapat mempunyai beberapa alasan; jumlah alasan tidak boleh dianggap jumlah pertandingan unik.

Runner publik belum dapat mendaftarkan sumber nyata. Adapter pembaca Parquet tidak mengubah aturan penerimaan sumber. Sampel sintetis tidak menjadi bukti performa model atau manfaat pengguna.

## Hasil pemeriksaan yang benar-benar dijalankan

| Pemeriksaan | Hasil |
| --- | --- |
| Regresi native supervisor dan pembatasan jalur fixture pipeline | 43 pemeriksaan lulus |
| Parser PowerShell | 6 file, 0 error |
| Freeze v2 | 11 ikatan checksum tetap valid |
| Integritas v1 | 81 file terlacak, 11 ikatan manifest, dan 8 artefak beku tetap sama |
| Percobaan pipeline di bawah Job Object | Batas commit efektif 10.999.996.416 byte dipasang sebelum worker berjalan; Python gagal startup; semua proses worker sudah berakhir |
| Pengujian Python baru | Belum berjalan, termasuk pengumpulan pytest dan pemeriksaan syntax oleh interpreter |
| Ekstraksi dan penulisan Parquet aktual | Belum berjalan |

Dua berkas pengujian Python sudah disiapkan: `tests/test_training_v2_features.py` dan `tests/test_training_v2_streaming.py`. Kasusnya mencakup angka rujukan yang dihitung langsung, cutoff/freshness, null, jenis bangunan, kepemilikan ambigu, eligibility, interleaving, duplikasi, tujuh titik crash, checkpoint stale, bagian rusak, source berubah, replay Parquet, serta penolakan sumber sebelum loader. Kasus-kasus tersebut belum boleh disebut lulus.

Bukti lokal:

- `data/manifests/v2/stage-5-6-status.json`
- `artifacts/training-v2/memory-tests-b43456ecf3cf47289078c3d3d0c3cdec/memory-tests.json`
- `artifacts/training-v2/pipeline-preflight-c5c4292d0564484591caf0bcb59951f3/run-summary.json`
- `artifacts/training-v2/pipeline-preflight-c5c4292d0564484591caf0bcb59951f3/worker/python-output.log`

Supervisor dan entrypoint lama diperluas untuk purpose `synthetic_pipeline_test`, dengan worker/path/argumen yang dibatasi. Checksum kode baru dicatat pada status tahap 5–6; status tahap 3–4 tetap menjadi catatan historis versi kode saat itu. Konfigurasi eksperimen beku dan seluruh v1 tetap utuh.

## Kendala interpreter dan pembuatan ulang environment

`Set-ExecutionPolicy Unrestricted -Scope Process` berhasil, tetapi `.venv` tetap menghasilkan `uv trampoline failed to spawn Python child process: permission denied (os error 5)`. Pengaturan tersebut hanya berlaku pada proses PowerShell yang sudah selesai, bukan perubahan kebijakan permanen.

Folder sistem yang diberikan pengguna, `C:\Users\User\AppData\Local\Python\bin`, juga ditolak saat diperiksa. Percobaan `python.exe` pada lokasi itu tidak dikenali sebagai executable yang dapat dijalankan dari lingkungan ini. Script rebuild berhenti pada preflight akses sebelum mengganti environment. `.venv` lama tidak dihapus atau dipindah; tidak ada dependensi yang diinstal.

`scripts/rebuild_training_v2_venv.ps1` sudah disiapkan untuk lingkungan yang dapat mengakses Python sistem. Script memerlukan CPython 3.11 atau 3.12 x64 dan uv yang dapat dijalankan. Ia memeriksa interpreter terlebih dahulu, membuat cadangan `.venv`, membangun environment langsung pada path final, memakai uv.lock dengan interpreter sistem, dan memeriksa import serta base prefix. Jika proses rebuild gagal, ia mencoba memulihkan environment lama dan menyimpan hasil gagal tanpa penghapusan rekursif. Jalur rebuild dan rollback ini belum diuji secara dinamis karena preflight terhalang.

Sinkronisasi memakai cache offline secara default, tanpa mengunduh interpreter. Jika cache tidak lengkap, script berhenti; parameter `-AllowNetwork` hanya untuk pelaksanaan yang memang mengizinkan jaringan. Bila uv tidak ada di PATH, berikan `-UvExecutable` dengan lokasi executable uv yang benar.

Setelah Python sistem dapat diakses, jalankan dari root project di PowerShell. Contoh pertama memakai folder yang diberikan pengguna; folder itu harus benar-benar berisi `python.exe` versi yang sesuai, atau ganti dengan path executable lengkap:

```powershell
& .\scripts\rebuild_training_v2_venv.ps1 -PythonExecutable 'C:\Users\User\AppData\Local\Python\bin'
& .\.venv\Scripts\python.exe -m pytest tests/test_training_v2_features.py tests/test_training_v2_streaming.py -q
& .\scripts\run_training_v2_fixture.ps1 -OutputDirectory (Join-Path $PWD ('artifacts/training-v2/pipeline-'+[guid]::NewGuid().ToString('N')))
```

Untuk melanjutkan pipeline yang checkpoint-nya sudah ada, gunakan folder supervisor baru dan berikan `-ResumePipelineDirectory` yang menunjuk folder pipeline lama. Runner menolak output supervisor yang sudah ada dan tetap membatasi worker/proses anak. Resume yang disiapkan ini harus lulus pengujian sebelum dipakai pada data nyata.

Tahap 5–6 baru dapat ditutup setelah pengujian Python, roundtrip fitur, dan kesetaraan crash/resume lulus. Tahap 7–12 serta penetapan ID sumber nyata tetap belum selesai. Tidak ada akses raw holdout v1, evaluasi holdout ulang, atau training pada pelaksanaan ini.

Referensi desain: [SQLite transaction control](https://docs.python.org/3.12/library/sqlite3.html#transaction-control), [SQLite synchronous/WAL](https://www.sqlite.org/pragma.html#pragma_synchronous), dan [PyArrow projected batch reader](https://arrow.apache.org/docs/python/generated/pyarrow.parquet.ParquetFile.html). Referensi desain tidak menggantikan pengujian implementasi di atas.
