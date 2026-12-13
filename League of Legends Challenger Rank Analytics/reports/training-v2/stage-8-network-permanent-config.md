# Konfigurasi permanen Hugging Face diterapkan; aktivasi sandbox belum terverifikasi

Tanggal: 12 Desember 2026 (WIB)

Konfigurasi permanen telah ditulis dan berhasil dibaca oleh API resmi Codex. Profil `managed` mengizinkan jaringan, mewarisi proteksi filesystem `:workspace`, dan memakai aturan domain khusus proyek ini. Koneksi HTTPS dari dalam sandbox belum berhasil dibuktikan pada sesi ini karena proses verifikasi tidak dapat memulai sandbox Windows.

## Perubahan yang diterapkan

- `C:\Users\User\.codex\config.toml`: migrasi `sandbox_mode` dan `[sandbox_workspace_write]` ke `default_permissions = "managed"` serta `[permissions.managed]`, dengan `extends = ":workspace"` dan `network.enabled = true`.
- `.codex/config.toml` proyek: mengaktifkan `features.network_proxy = true` dan mengizinkan `**.huggingface.co` serta `**.hf.co`. Pola tersebut mencakup domain utama dan subdomain masing-masing.
- Default jaringan pengguna sebelumnya sudah aktif. Migrasi mempertahankan default tersebut dan semua pengaturan pengguna lainnya; pemfilteran domain diterapkan khusus proyek ini.
- Cadangan asli: `C:\Users\User\.codex\config.toml.before-huggingface-20261212T061821744743Z.bak`.

Dokumentasi resmi menjelaskan bahwa profil izin dan konfigurasi sandbox lama tidak digabungkan; aturan domain membutuhkan proxy jaringan aktif. Lihat [Permissions](https://learn.chatgpt.com/docs/permissions).

## Verifikasi

| Pemeriksaan | Hasil |
| --- | --- |
| Parsing TOML dan pemeriksaan pengaturan lain tetap sama | Lulus |
| `codex app-server --strict-config --print-startup-config` | Lulus, exit 0 |
| `config/read` dengan root proyek | Profil `managed`, jaringan aktif, proxy aktif, kedua aturan domain terbaca |
| `permissionProfile/list` | `managed` tersedia dan `allowed: true` |
| `configRequirements/read` | `requirements: null` pada konteks pengguna yang diuji |
| HTTPS host di luar sandbox | HTTP 200 OK |
| HTTPS dari sandbox sesi lama | Masih gagal tersambung |
| Perintah HTTPS melalui sandbox baru dan profil `managed` | Sandbox gagal dimulai, koneksi belum diuji |

Kegagalan terakhir dari `command/exec`:

```text
exec failed: windows sandbox: app runtime provisioning service is unavailable; refusing helper fallback
```

Tidak ada perubahan kebijakan administrator yang diperlukan berdasarkan konfigurasi efektif yang diperiksa. Tidak ada perubahan firewall Windows, proxy sistem, atau pembatasan filesystem.

## Aktivasi yang masih diperlukan

Tutup aplikasi Codex, buka kembali, lalu mulai sesi baru pada proyek ini. Jalankan pemeriksaan HTTPS dan preflight dari dalam sandbox baru. Jika error layanan provisioning tetap muncul setelah aplikasi dibuka ulang, masalah layanan runtime perlu ditangani melalui aplikasi; perubahan konfigurasi ini belum membuktikan layanan tersebut berfungsi.

Keberhasilan yang dicari adalah `metadata_network_probe.status: passed` ketika preflight dijalankan tanpa eskalasi keluar sandbox. Hasil preflight dari pelaksanaan sebelumnya hanya membuktikan jalur eksekusi di luar sandbox. Tahap 8 tetap mempunyai prasyarat cohort dan adapter yang terpisah.

Bukti mesin:

- `artifacts/training-v2/network-permissions/configuration-plan.json`
- `artifacts/training-v2/network-permissions/configuration-applied.json`
- `artifacts/training-v2/network-permissions/effective-verification.json`

Kode analitik, dependensi, sumber beku, serta cohort tidak diubah. Tidak ada pengunduhan event, profiling, atau training nyata. Verifikasi konfigurasi menggantikan kebutuhan mengulang suite pengujian analitik untuk perubahan ini.
