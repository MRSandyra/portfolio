# Hasil tahap 1 dan 2 — training v2, anggaran 12 GB

Tanggal audit UTC: 2026-12-12T02:13:31.6848881+00:00

Tahap 1 selesai. Audit metadata tahap 2 selesai; penetapan cohort nyata v2 masih menunggu verifikasi ID dan pilihan sumber/protokol. Tidak ada training, instalasi dependensi, atau unduhan event pertandingan.

## Baseline repository dan artefak

- Commit: 453025ce53a11aad0b7e3033f86e0959938996cc
- Git root: D:/My Life/Projects/portfolio
- File v1 terlacak yang dicatat checksum-nya: 81.
- Ikatan checksum manifest terverifikasi: 11; artefak beku terverifikasi: 8; kegagalan integritas: 0.
- Model dan bundle hanya di-hash, tidak dideserialisasi. File raw sama sekali tidak dibuka oleh audit baseline.
- Status v1 tetap final_holdout_consumed, release_count 1. Manifest, kontrak, model, prediksi, dan laporan v1 tidak diubah.
- Perubahan pengguna yang sudah ada: README.md pada direktori portfolio induk; tidak disentuh.
- Ruang disk bebas saat baseline: sekitar 562.3 GB desimal (523.7 GiB).
- Sebelas versi dependensi yang diperiksa cocok dengan uv.lock berdasarkan metadata instalasi. Import/runtime belum terbukti: interpreter Python ditolak oleh akses lingkungan.
- RAM 31 GB berasal dari informasi pengguna. Pengukuran fisik via CIM tidak tersedia. Pembatas 12 GB belum dipasang; itu pekerjaan tahap 4.

## Sumber yang terverifikasi pada tingkat metadata

| Sumber | Revision | Hasil audit |
| --- | --- | --- |
| GPTilt enriched events | b7f92499d7efd7990e40c992d305e099c12e8374 | 12,346,435 event, 275 kolom, 2.382 GB Parquet aktif; bukan jumlah pertandingan |
| GPTilt companion matches | af4114853dee536a25dc731b6e7ec1336db13196 | COUNT(DISTINCT matchId) = 10.002, tanpa ID duplikat lintas tiga view metadata aktif |
| GPTilt snapshot 15 menit | 5ee3d277be1e26ce4fb9aa62dc8bbd522c0146a1 | Tidak memenuhi kontrak dua horizon 10/20 menit secara langsung |
| GPTilt esports matches | 9546829ad1ac1faf3bdb28f20e10fb4374fa67a6 | Metadata kompetisi profesional; populasi dan ketersediaan state 10/20 belum cocok/terverifikasi |
| Riot Match-V5 | Dokumentasi resmi | Kandidat sumber baru; membutuhkan API key yang sah dan adapter. Belum ada request data pertandingan |

Kartu basic/matches mendeskripsikan metadata yang bisa di-join dengan enriched events. Audit ini belum membuktikan cakupan identitas satu-ke-satu pada file event; angka kandidat di bawah bersyarat pada verifikasi tersebut.

### Jumlah dan periode indeks metadata

| Region | ID unik | Awal UTC | Akhir UTC | Patch |
| --- | ---: | --- | --- | --- |
| americas | 3,334 | 2025-04-01 00:01:34.202 | 2025-04-19 16:31:07.974 | 15.6, 15.7, 15.8 |
| asia | 3,334 | 2025-03-01 02:08:49.343 | 2025-04-19 15:57:42.272 | 15.4, 15.5, 15.6, 15.7, 15.8 |
| europe | 3,334 | 2025-02-17 13:43:29.211 | 2025-05-16 09:51:37.588 | 15.3, 15.4, 15.9, 15.10 |

Jumlah total 10.002 berasal dari kueri COUNT(DISTINCT matchId), bukan pembagian jumlah event dengan rata-rata event/game. Kueri hanya memilih region, matchId, gameStartTimestamp, dan gameVersion; tidak meminta outcome atau statistik gameplay.

### Pengurangan aritmetis terhadap cohort v1

| Region | ID metadata | Unit Riot v1 yang sudah terdaftar | Sisa aritmetis bersyarat |
| --- | ---: | ---: | ---: |
| americas | 3,334 | 2,105 | 1,229 |
| asia | 3,334 | 105 | 3,229 |
| europe | 3,334 | 800 | 2,534 |

Total sisa aritmetis adalah 6.992 HANYA jika seluruh ID cohort Riot v1 ada dan terpisah pada indeks companion ini. Membership individual belum diverifikasi. Ini bukan 6.992 pertandingan training baru yang sudah terbukti, bukan izin training, dan belum dikurangi validation/holdout maupun quality/eligibility. Jumlah training v2 yang diotorisasi saat ini: 0.

Diamond 9.879 tidak dikurangkan dari indeks Riot: identitas dan sumbernya berbeda. Americas 300 adalah provenance lama, bukan pool independen baru yang otomatis ditambahkan.

### Periode evaluasi dan batas klaim

- Akhir waktu pertandingan holdout v1 dari manifest: 2025-05-15T20:43:07.584Z.
- Hanya satu record metadata aktif lebih akhir daripada waktu tersebut. Timestamp maksimum record itu sama dengan maksimum cohort Europe diagnostik v1: 2025-05-16T09:51:37.588Z.
- Tidak ada record metadata aktif yang lebih akhir daripada pertandingan terakhir yang sudah tercatat pada cohort Riot v1. Karena itu belum ada bukti pool evaluasi prospektif yang lebih baru dari seluruh jendela v1.
- Ini tidak melarang rancangan eksperimen historis v2 dengan ID baru dan split waktu yang sah. Rancangan tersebut masih perlu verifikasi ID, cakupan event, peran split asal, dan holdout baru; hasilnya tidak boleh disebut evaluasi pada periode yang lebih baru dari v1.
- Metadata basic diperbarui Juli 2025, tetapi itu tidak membuktikan adanya pertandingan Juli. Tanggal pertandingan harus diperiksa langsung dari metadata.
- Tiga file matches/train_region_*.parquet ada di Hub namun tidak tercantum pada konfigurasi matches aktif. Hash/ukuran tercatat; jumlah dan periodenya belum terbukti. Konsol SQL menolak akses file eksternal, dan pembatasan itu tidak dilewati.

### Schema dan ukuran event

- Semua 11 kolom dasar yang diperiksa serta lima keluarga statistik untuk 10 slot tersedia pada schema sumber. Keberadaan kolom bukan bukti setiap nilainya lengkap.
- Snapshot yang benar-benar tersedia, game pendek, kepemilikan event, dan kelengkapan per pertandingan baru diaudit pada tahap ekstraksi yang diizinkan.
- Ukuran Parquet aktif 2,382 GB dan perkiraan representasi Arrow 2,655 GB tidak sama dengan peak RAM pandas/training. Nilai Hub usedStorage juga mencakup penyimpanan repository/history, bukan ukuran unduhan aktif.

| Split event | Baris event | Parquet aktif (byte) | Jumlah file |
| --- | ---: | ---: | ---: |
| train_region_americas | 4,013,072 | 775,305,128 | 98 |
| test_region_americas | 124,395 | 24,261,663 | 4 |
| train_region_asia | 3,879,978 | 738,744,197 | 95 |
| test_region_asia | 272,285 | 52,159,299 | 7 |
| train_region_europe | 2,706,790 | 528,631,541 | 68 |
| test_region_europe | 1,349,915 | 263,156,025 | 34 |

## Lokasi v2

- Dibuat sekarang: data/manifests/v2 untuk inventaris dan bukti metadata; reports/training-v2 untuk laporan; dua helper audit PowerShell di scripts/.
- Tetap usulan: kontrak model-input-v2, fitur data/processed/v2, serta checkpoint/profil/model artifacts/training-v2/<run-id>. Belum ada dataset event atau model baru di lokasi itu.

## Kendala nyata dan langkah berikutnya

1. Pilih jalur sumber untuk protokol tahap 3: ekspansi historis bersyarat, atau pengumpulan ranked+timeline baru melalui Riot untuk jendela yang lebih baru.
2. Verifikasi allowlist ID dan pemisahan cohort sebelum event dibaca. Jangan mengambil utuh partisi train_region_europe yang mengandung holdout v1.
3. Perbaiki akses interpreter pada lingkungan pelaksanaan sebelum tahap implementasi/profiling Python. .venv ada, tetapi uv trampoline gagal memulai interpreter karena akses ditolak; audit ini tidak memasang ulang dependensi atau mengubah izin.
4. Akses HTTPS dari shell juga ditolak. Browser berhasil membaca metadata publik; kemampuan itu bukan bukti bahwa worker akuisisi Python dapat mengunduh data. Konektivitas worker harus diverifikasi kemudian.
5. Tetapkan dan uji pembatas memori pada tahap 4 sebelum profiling data nyata. Tidak ada klaim 12 GB sudah ditegakkan saat ini.

Pekerjaan dihentikan pada batas tahap 1 dan 2 sesuai instruksi pengguna. Tahap 3–12 belum dijalankan.

## Bukti yang dapat dibaca ulang

- data/manifests/v2/baseline-inventory.json: checksum, status repo, versi, resource, dan artefak v1.
- data/manifests/v2/source-metadata-evidence.json: URL, revision, SQL, hasil agregat, schema, ukuran, serta batas verifikasi.
- data/manifests/v2/source-inventory.json: interpretasi kandidat, status admission, dan rute sumber berikutnya.
- [Hub event metadata](https://huggingface.co/api/datasets/gptilt/lol-ultimate-events-challenger-10m) dan [ukuran event](https://datasets-server.huggingface.co/size?dataset=gptilt%2Flol-ultimate-events-challenger-10m).
- [Hub companion metadata](https://huggingface.co/api/datasets/gptilt/lol-basic-matches-challenger-10k) dan [konsol metadata](https://huggingface.co/datasets/gptilt/lol-basic-matches-challenger-10k/viewer/matches/region_americas).
- [Riot Developer Portal](https://developer.riotgames.com/docs/portal) dan [Match-V5](https://developer.riotgames.com/apis#match-v5/GET_getTimeline).
