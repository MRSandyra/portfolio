# Akses HTTPS Hugging Face terverifikasi melalui izin eksekusi

Tanggal: 12 Desember 2026 (WIB)

Hambatan akses jaringan berhasil diatasi untuk perintah yang mendapat izin eksekusi di luar sandbox. Preflight Python proyek mengakses API metadata Hugging Face dan memverifikasi revision sumber yang dibekukan. Kebijakan jaringan sandbox tetap terbatas; hasil ini tidak berarti akses jaringan permanen telah diaktifkan untuk semua perintah atau sesi.

| Pemeriksaan | Hasil |
| --- | --- |
| `curl.exe -I https://huggingface.co` dalam sandbox | Gagal tersambung ke port 443 |
| Perintah yang sama dengan izin keluar sandbox | HTTP 200 OK |
| Preflight `.venv` Python dengan izin keluar sandbox | `metadata_network_probe.status: passed` |
| Revision metadata | `af4114853dee536a25dc731b6e7ec1336db13196`, sesuai sumber beku |

Perbedaan hasil pada permintaan yang sama menempatkan hambatan akses pada konteks izin eksekusi. Mekanisme izin perintah yang tersedia telah mencukupi untuk mengakses endpoint yang diuji.

## Menjalankan pemeriksaan berikutnya

Dari root proyek di PowerShell:

```powershell
$preflightOutput = Join-Path $PWD ('artifacts/training-v2/stage8-network-' + [guid]::NewGuid().ToString('N'))
& .\.venv\Scripts\python.exe scripts/preflight_training_v2_stage8.py --output $preflightOutput
```

Jika dijalankan oleh agen Codex dengan sandbox jaringan terbatas, gunakan mekanisme permintaan izin eksekusi (`sandbox_permissions: require_escalated`) untuk perintah ini. Izin tersebut menentukan konteks eksekusi; tidak ada argumen Python yang membuka jaringan sandbox. Perintah baru atau sesi berikutnya dapat memerlukan persetujuan lagi sesuai izin yang tersimpan.

## Status tahap 8

Preflight keseluruhan masih `blocked`, dengan tiga prasyarat yang tersisa:

1. Allowlist ID pertandingan dan membership cohort nyata belum didaftarkan.
2. Kebijakan sumber beku belum mengizinkan parsing event nyata.
3. Verifier enrollment dan adapter event Hugging Face belum terintegrasi.

Blocker akses HTTPS tidak lagi muncul pada preflight yang dijalankan dengan izin tersebut. Tidak ada profiling atau training nyata; jumlah pertandingan yang diproses tetap 0.

Bukti terbaru:

- `artifacts/training-v2/stage8-network-authorized-20261212-01/preflight.json`
- `artifacts/training-v2/stage8-network-authorized-20261212-01/network-diagnosis.json`
- `artifacts/training-v2/stage8-network-authorized-20261212-01/previous-network-status.json`
- `data/manifests/v2/stage-8-network-status.json`

Laporan diagnosis sebelumnya tetap menjadi catatan historis. Status terbaru tercantum dalam manifest jaringan dan laporan ini. Kode implementasi, dependensi, firewall, proxy, serta kebijakan sumber tidak diubah. Verifikasi berupa permintaan HTTPS langsung dan preflight metadata; suite pengujian tidak diulang.
