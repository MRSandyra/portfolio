# Diagnosis WinError 10013: izin koneksi keluar masih ditolak

Tanggal: 12 Desember 2026 (WIB)

Koneksi belum berhasil dipulihkan dan tahap 8 belum berjalan. Pemeriksaan mempersempit masalah ke izin koneksi keluar pada worker. Sesi eksekusi ini memang dikonfigurasi dengan akses jaringan terbatas; worker tidak mempunyai fasilitas untuk mengubah izin sesi tersebut. Tidak ada perbaikan jaringan yang diterapkan pada pelaksanaan ini.

## Hasil pemeriksaan langsung

| Pemeriksaan | Hasil |
| --- | --- |
| Python `.venv` | Berfungsi, Python 3.12.16 |
| Pembuatan socket TCP | Berhasil |
| Resolusi DNS `huggingface.co` | Berhasil, 12 hasil alamat saat diperiksa |
| Proxy yang ditemukan urllib | Tidak ada |
| Proxy WinHTTP | Direct access, tanpa proxy |
| HTTPS ke API metadata Hugging Face | Ditolak dengan errno 13 / WinError 10013 |
| Pembacaan profil firewall Windows | Ditolak: akses resource CIM tidak tersedia |

Microsoft mendefinisikan [WSAEACCES/10013](https://learn.microsoft.com/en-us/windows/win32/winsock/windows-sockets-error-codes-2) sebagai penolakan izin akses socket. Error tersebut sendiri tidak mengidentifikasi satu rule firewall tertentu. Karena pemeriksaan profil firewall juga ditolak, rule atau filter Windows yang spesifik belum dapat dipastikan. Tidak ada dasar untuk mengklaim firewall telah diperbaiki.

Konteks izin sesi menyatakan jaringan dibatasi. Ini merupakan batas lingkungan eksekusi yang perlu diubah melalui mekanisme izin aplikasi/pengelola lingkungan. Menulis ulang kode project, membuat ulang `.venv`, atau mengulang request tidak memberikan izin jaringan tersebut.

## Hasil pengulangan preflight tahap 8

Preflight diulang setelah diagnosis dengan revision companion yang dibekukan. Ia hanya meminta metadata repository, tanpa meminta event atau shard. Hasilnya tetap:

```text
status: blocked
profiling_performed: false
actual_real_matches_processed: 0
metadata_network_probe: URLError / WinError 10013
```

Prasyarat lain juga tetap belum selesai: allowlist ID cohort nyata, verifier enrollment, dan adapter event Hugging Face. Kebijakan sumber beku tidak diubah untuk melewati prasyarat tersebut. Tidak ada streaming event, pembukaan raw holdout, atau training data nyata.

## Tindakan yang diperlukan

1. Sediakan sesi/worker yang mempunyai izin koneksi HTTPS keluar ke Hugging Face melalui pengaturan izin aplikasi atau pengelola lingkungan yang berwenang.
2. Ulangi preflight dan pastikan `metadata_network_probe.status` menjadi `passed`.
3. Tuntaskan verifikasi ID, manifest enrollment, dan adapter sumber, lalu jalankan profiling 200–500 pertandingan development di bawah limiter 12 GB.

Nama dan lokasi pengaturan jaringan bergantung pada aplikasi/pengelola sesi; laporan ini tidak mengasumsikan suatu menu atau file konfigurasi tertentu. Tidak ada perubahan firewall, proxy, Winsock, ACL, atau kebijakan keamanan permanen pada pelaksanaan ini.

Perintah pemeriksaan yang sudah tersedia, dijalankan dari root project di PowerShell:

```powershell
$out = Join-Path $PWD ('artifacts/training-v2/stage8-'+[guid]::NewGuid().ToString('N'))
& .\.venv\Scripts\python.exe scripts/preflight_training_v2_stage8.py --output $out
```

Keberhasilan perintah pemeriksaan tidak berarti sumber diizinkan; lihat status dan daftar blocker dalam `preflight.json`.

Bukti terbaru:

- `artifacts/training-v2/stage8-network-diagnosis-5f8ec1acf6bb447e9249d3a8495a2097/diagnosis.json`
- `artifacts/training-v2/stage8-network-diagnosis-5f8ec1acf6bb447e9249d3a8495a2097/preflight/preflight.json`
- `data/manifests/v2/stage-8-network-status.json`

Hasil tahap 7 tetap tercatat pada manifest sebelumnya: 251 pemeriksaan lulus. Pengujian tersebut tidak diulang pada diagnosis jaringan ini karena tidak ada perubahan kode implementasi atau dependensi.
