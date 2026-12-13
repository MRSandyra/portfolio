# Percobaan tahap 8: terblokir sebelum profiling data nyata

Tanggal: 12 Desember 2026 (WIB).

Atas permintaan menjalankan tahap 8, pemeriksaan sumber dan preflight dijalankan dari sandbox tanpa eskalasi. Akses metadata HTTPS Python lulus. Profiling 200–500 pertandingan development dan training baseline belum dijalankan karena enrollment dan adapter sumber nyata belum diimplementasikan. Dataset yang sama, `gptilt/lol-ultimate-events-challenger-10m`, tetap merupakan kandidat sumber yang sudah dicantumkan dalam protokol v2. Pengguna mengonfirmasi ingin tetap memakai dataset tersebut.

Koreksi penjelasan: versi awal laporan ini terlalu jauh memperlakukan ketiadaan `queueId`, `mapId`, dan `gameMode` sebagai penghambat teknis mutlak. Extractor v2 yang ada hanya menolak nilai yang bertentangan ketika kolom itu tersedia; kolom yang tidak tersedia tidak otomatis menolak pertandingan. Ketidaktersediaannya membatasi verifikasi klaim populasi, tetapi tidak membuktikan bahwa dataset harus diganti atau membutuhkan sumber baru agar dapat diproses. Bukti percobaan asli tetap dipertahankan sebagai catatan historis.

## Hasil pemeriksaan

| Pemeriksaan | Hasil |
| --- | --- |
| Probe HTTPS metadata companion | `passed`; revision sesuai sumber beku |
| Metadata companion Asia pada revision beku | 3.334 ID unik; checksum file sesuai bukti sumber beku |
| Identitas cohort diagnostik Asia v1 | 105 ID ditemukan seluruhnya melalui proyeksi kolom `matchId` dari artefak prediksi lama |
| ID metadata Asia di luar 105 ID tersebut | 3.229 kandidat; belum merupakan cohort terdaftar |
| Pemisahan dari cohort Riot v1 lainnya | Namespace platform terpisah dari Americas/Europe diagnostik; seluruh waktu kandidat mendahului interval holdout v1 |
| Metadata populasi yang diwajibkan | `queueId`, `mapId`, dan `gameMode` tidak tersedia pada companion dan skema shard event yang diperiksa |
| Indeks identitas shard event Asia pertama | 39.830 baris identitas, 33 ID; seluruh 33 ID termasuk diagnostik Asia v1 yang harus dikecualikan |
| Integritas file v1 | 89 checksum lulus: 81 file terlacak dan 8 artefak |
| Ikatan protokol beku | 11 checksum lulus |
| Pertandingan development nyata yang diprofilkan | 0 |
| Training nyata | Tidak dijalankan |

Jumlah 3.229 adalah hasil pencocokan identitas metadata. Angka tersebut bukan jumlah pertandingan yang sudah diterima, terverifikasi cakupan event-nya, memenuhi kedua horizon, atau siap dilatih. Pemetaan seluruh split event dan pembagian temporal v2 belum dibekukan.

## Keterbatasan verifikasi populasi

`data/manifests/v2/experiment-protocol.json` menetapkan populasi berikut:

```json
{"queue_id": 420, "map_id": 11, "mode": "CLASSIC"}
```

File companion aktif `matches/region_asia-00000.parquet` pada revision `af4114853dee536a25dc731b6e7ec1336db13196` memiliki 49 kolom, tetapi tidak memiliki tiga kolom tersebut. Skema shard `events/train_region_asia-00000.parquet` pada revision event `b7f92499d7efd7990e40c992d305e099c12e8374` memiliki 275 kolom dan juga tidak memiliki ketiganya. Skema file companion Asia tambahan yang tidak termasuk konfigurasi aktif juga diperiksa; file itu tidak didaftarkan sebagai sumber.

Keterangan sumber tentang pemain Challenger dan pertandingan ranked tidak memberikan bukti per-ID bahwa queue-nya 420. Nilai queue, map, dan mode tidak diisi dengan konstanta atau disimpulkan dari label dataset. Pemeriksaan ini tidak mengklaim telah memeriksa skema setiap shard event. Klaim kecocokan queue 420/map 11/mode CLASSIC harus tetap diberi batasan verifikasi apabila memakai sumber yang tersedia.

Penghambat teknis yang masih berlaku adalah belum adanya enrollment cohort nyata serta verifier enrollment dan adapter event. `governance.py` saat ini hanya menerima fixture sintetis; `preflight.py` selalu menambahkan penghambat adapter dan menetapkan `status="blocked"`. Membuat sumber nyata dapat diproses memerlukan implementasi tersebut, bukan mengganti dataset. Aturan beku menyediakan mekanisme manifest enrollment terpisah; flag pada kebijakan lama tidak diubah untuk melewati pemeriksaan.

## Batas pembacaan dan perubahan

Pembacaan row pada companion hanya memproyeksikan metadata identitas, waktu, durasi, versi, region, dan platform. Pada shard event pertama, hanya `matchId` dan `gameStartTimestamp` yang didekode untuk indeks identitas; footer Parquet dibaca untuk memeriksa skema. Kolom event payload dan outcome tidak didekode. Indeks tersebut menunjukkan bahwa mengambil shard awal secara langsung akan mencakup ID diagnostik v1.

Raw v1, termasuk raw holdout v1, tidak dibuka. Model v1 tidak dideserialisasi. Tidak ada cohort nyata yang didaftarkan, tidak ada holdout v2 yang dibuka, dan tidak ada worker profiling yang diluncurkan. Protokol, kontrak, kebijakan sumber, konfigurasi jaringan, dependensi, serta kode implementasi pipeline tidak diubah. Suite pengujian analitik tidak diulang karena perubahan hanya berupa bukti dan laporan pemeriksaan.

## Syarat untuk melanjutkan

1. Tetap gunakan dataset event yang sama pada revision sumber yang telah dicatat. Perlakukan kolom populasi yang tidak tersedia sebagai keterbatasan verifikasi, tanpa mengarang nilainya atau mengklaim verifikasi per-ID yang belum dilakukan.
2. Tuntaskan pemetaan split sumber dan cakupan event per ID, lalu bekukan manifest enrollment dan pembagian waktu tanpa outcome. Protokol v2 saat ini menargetkan ID baru dari dataset yang sama dan tetap mengecualikan cohort v1.
3. Implementasikan serta uji verifier enrollment dan adapter event yang menolak sumber atau ID di luar pendaftaran sebelum parsing. Hubungkan preflight ke hasil verifikasi nyata agar statusnya mengikuti kesiapan aktual.
4. Setelah syarat tersebut terpenuhi, jalankan profiling 200–500 pertandingan development melalui supervisor memori 12 GB, kemudian ukur ekstraksi, penulisan, preprocessing, baseline, throughput, durasi, dan disk.

## Bukti

- Status ringkas: `data/manifests/v2/stage-8-attempt-status.json`.
- Bukti lengkap: `artifacts/training-v2/stage8-attempt-a202a3ed8a0f41cb88761068f76b5ddc/stage8-attempt.json`.
- Preflight: `artifacts/training-v2/stage8-attempt-a202a3ed8a0f41cb88761068f76b5ddc/preflight/preflight.json`.
- Pemeriksaan integritas: `artifacts/training-v2/stage8-attempt-a202a3ed8a0f41cb88761068f76b5ddc/v1-integrity-check.json`.
- Metadata kandidat, belum didaftarkan: `artifacts/training-v2/stage8-attempt-a202a3ed8a0f41cb88761068f76b5ddc/candidate-metadata-only.json`.
- Snapshot metadata sumber dan footer: subfolder `source-evidence/` pada folder percobaan tersebut; checksum tercantum dalam bukti lengkap.

Tahap 8 belum selesai. Hasil percobaan ini adalah bukti penghambat dan verifikasi identitas awal, bukan hasil profiling atau training.
