# Audit akhir tahap 1–12
Waktu: 12-12-2026 19:50 WIB. Status: seluruh tahap selesai dan seluruh pemeriksaan penerimaan dalam lingkup audit lulus.

| Tahap | Status | Bukti penerimaan |
|---|---|---|
| 1 | Lulus | data/manifests/v2/stages-1-8-audit.json |
| 2 | Lulus | data/manifests/v2/stages-1-8-audit.json |
| 3 | Lulus | data/manifests/v2/stages-1-8-audit.json |
| 4 | Lulus | data/manifests/v2/stages-1-8-audit.json |
| 5 | Lulus | data/manifests/v2/stages-1-8-audit.json |
| 6 | Lulus | data/manifests/v2/stages-1-8-audit.json |
| 7 | Lulus | data/manifests/v2/stages-1-8-audit.json |
| 8 | Lulus | data/manifests/v2/stage-8-completion-audited.json |
| 9 | Lulus | data/manifests/v2/stage-9-completion.json |
| 10 | Lulus | data/manifests/v2/stage-10-completion.json |
| 11 | Lulus | data/manifests/v2/stage-11-completion.json |
| 12 | Lulus | data/manifests/v2/stage-12-completion.json |

## Pengujian dan integritas
Regresi baru setelah holdout dikunci: 260 uji Python lulus. Pemeriksaan native baru: 17 protokol dan 53 memori lulus, total 330. Kode implementasi/pengujian beku sebanyak 58 file tetap cocok dengan stage 12. 416 binding checksum diperiksa, dengan transisi kode stage 11 yang sudah diaudit dinyatakan secara eksplisit. Tidak ada perubahan kode training setelah release.

Snapshot baseline v1 berisi 89 file. Sebanyak 88 tetap identik; README.md adalah satu pembaruan dokumentasi yang diminta pengguna. Salinan README lama dipertahankan dengan checksum baseline dan catatan before/after ada pada data/manifests/v2/readme-documentation-update.json. Snapshot, model, prediksi dan hasil eksperimen lama tidak ditulis ulang. Validator snapshot lama yang menuntut README identik secara byte akan menunjukkan perbedaan dokumentasi ini; perbedaan tersebut bukan perubahan data/model dan tidak disembunyikan sebagai checksum identik.

## Dataset tidak ditambah
Source dan enrollment sama dengan tahap 8–12: gptilt/lol-ultimate-events-challenger-10m, revision b7f92499d7efd7990e40c992d305e099c12e8374, split train_region_asia, enrollment SHA-256 8e96af1996c8b651bc4f7ac8e3c6b8a0f5fe7a72f959a2eeced59f73fb3e9d20.

Membership dan split dihitung ulang dari metadata tanpa outcome; seluruh 95 shard diverifikasi kembali terhadap sumber pin, termasuk 3.879.978 baris identitas/waktu dan 738.744.197 byte cache. Enrollment tetap 2.983 ID unik: 2.088 train, 447 validation, 448 holdout. Profil 450 adalah subset, bukan tambahan. Development lengkap memproses 2.469 ID; holdout memproses 441 ID. Total 2.910 ID unik diproses dari enrollment yang sama, dengan 66+7 pengecualian cakupan. Tidak ada ID baru.

Membership refit diverifikasi dari kolom identitas, waktu dan eligibility fitur tahap 9: 2.327 (10m) dan 1.767 (20m), cocok dengan checksum membership fit tahap 10. Holdout eligible 421 (10m), 329 (20m); cohort horizon bertumpang tindih dan tidak dijumlahkan. Hanya kolom metadata identitas/waktu/eligibility dibaca dalam pemeriksaan ini; outcome, tabel prediksi dan payload event tidak dibaca ulang untuk evaluasi.

## Batas memori
| Tahap real-data | Peak private memory total tersampel | Anggaran |
|---|---:|---:|
| 8 | 420.84 MB | 12 GB |
| 9 | 606.74 MB | 12 GB |
| 10 | 362.84 MB | 12 GB |
| 11 | 384.29 MB | 12 GB |
| 12 | 269.52 MB | 12 GB |

Native worker job efektif 10.999.996.416 byte, ditambah reserve supervisor 1.000.000.000 byte, di bawah 12.000.000.000 byte total. Limiter terpasang sebelum worker berjalan dan semua worker telah berakhir. Peak private memory regression baru 491.77 MB; audit metadata ini 324.40 MB. Native limiter yang sama digunakan pada audit; tidak ada training berat paralel. Sampling bukan peak historis atomik atau cap seluruh RAM fisik komputer.

## Release dan batas interpretasi
Release v2 tetap satu kali. Tiga penolakan aktual diverifikasi tanpa pembacaan payload: admission development real, refit tahap 10 dan pembuatan release baru. Model/bundle, prediksi dan metrik final tetap cocok dengan hasil stage 11. Audit ini tidak melakukan fit, inference, rescoring atau jaringan.

queueId/mapId/gameMode belum tersedia untuk verifikasi populasi per pertandingan; nilainya tidak dikarang. Populasi diidentifikasi melalui pemain Challenger dan bisa bercampur tier. Asia v2 berbeda dari Americas-development/Europe-holdout v1 sehingga hasilnya bukan perbandingan peningkatan terkontrol. Riwayat percobaan yang terblokir/gagal tetap disimpan; status penerimaan mengikuti audit dan completion akhir yang disegel, bukan status percobaan lama.

## Bukti
- Status terkini: data/manifests/v2/stages-1-12-audit.json.
- Detail: artifacts/training-v2/stages-1-12-review-1797077173962/audit-details.json.
- Resource audit: artifacts/training-v2/stages-1-12-review-1797077173962/review-resource-summary.json.
- Pembaruan README: data/manifests/v2/readme-documentation-update.json.
