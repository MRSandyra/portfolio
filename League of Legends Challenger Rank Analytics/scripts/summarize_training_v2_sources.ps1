<#
Summarize captured public metadata for training-v2 stages 1 and 2.
This command does not fetch data, open raw files, train, or grant cohort access.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$manifestDirectory = Join-Path $projectRoot 'data/manifests/v2'
$reportDirectory = Join-Path $projectRoot 'reports/training-v2'
$inventoryPath = Join-Path $manifestDirectory 'source-inventory.json'
$reportPath = Join-Path $reportDirectory 'stage-1-2-audit.md'
foreach ($path in @($inventoryPath, $reportPath)) {
    if (Test-Path -LiteralPath $path) { throw "Refusing to replace an existing audit: $path" }
}

$baseline = Get-Content -Raw -LiteralPath (Join-Path $manifestDirectory 'baseline-inventory.json') | ConvertFrom-Json
$evidence = Get-Content -Raw -LiteralPath (Join-Path $manifestDirectory 'source-metadata-evidence.json') | ConvertFrom-Json
if ($baseline.status -ne 'complete') { throw 'Stage 1 baseline integrity did not pass' }
$totalEvents = ($evidence.events_source.splits | Measure-Object -Property event_rows -Sum).Sum
$totalBytes = ($evidence.events_source.splits | Measure-Object -Property parquet_bytes -Sum).Sum
if ($totalEvents -ne $evidence.events_source.event_rows_total -or $totalBytes -ne $evidence.events_source.current_parquet_bytes) {
    throw 'Event metadata split totals do not reconcile'
}
$all = $evidence.companion_metadata.query_results | Where-Object region -eq 'ALL'
$regions = @($evidence.companion_metadata.query_results | Where-Object region -ne 'ALL')
if (($regions | Measure-Object -Property metadata_rows -Sum).Sum -ne $all.metadata_rows -or $all.metadata_rows -ne $all.unique_match_ids) {
    throw 'Companion metadata counts do not reconcile'
}

$cohortByRegion = @{
    americas = @('development_americas_2000','diagnostic_americas_test_105')
    asia = @('diagnostic_asia_105')
    europe = @('diagnostic_europe_test_300','future_europe_500')
}
$candidateBounds = @(foreach ($region in $regions) {
    $known = @($baseline.v1.cohorts | Where-Object { $_.key -in $cohortByRegion[$region.region] })
    $used = ($known | Measure-Object -Property units -Sum).Sum
    [ordered]@{
        region = $region.region; configured_metadata_unique_ids = $region.unique_match_ids
        v1_registered_riot_units = [long]$used
        arithmetic_remainder_if_v1_ids_are_present_and_disjoint = [long]$region.unique_match_ids - [long]$used
        known_v1_cohorts = @($known | ForEach-Object key)
        individual_new_ids_verified = $false
        enriched_event_coverage_verified = $false
        eligible_at_10_or_20_minutes_verified = $false
        authorized_training_v2_matches = 0
    }
})
$conditionalRemainderTotal = 0L
foreach ($candidate in $candidateBounds) {
    $conditionalRemainderTotal += [long]$candidate.arithmetic_remainder_if_v1_ids_are_present_and_disjoint
}
$diagnostic = Get-Content -Raw -LiteralPath (Join-Path $projectRoot 'data/manifests/europe-test-300.json') | ConvertFrom-Json
$diagnosticLatest = ([DateTimeOffset]$diagnostic.time_range_utc.end).ToUnixTimeMilliseconds()
$holdoutLatest = ([DateTimeOffset]$baseline.v1.holdout_period_from_manifest_only.end).ToUnixTimeMilliseconds()
if ($all.latest_start_ms -ne $diagnosticLatest) { throw 'Recheck chronology inference; latest metadata timestamp differs from diagnostic manifest' }
if ($holdoutLatest -ne 1747341787584) { throw 'Captured SQL uses a different holdout time boundary' }
$inventory = [ordered]@{
    schema_version = 1; audit_kind = 'training_v2_stage_2_source_inventory'
    captured_at_utc = [DateTimeOffset]::UtcNow.ToString('o')
    status = 'metadata_audit_complete_cohort_admission_pending'
    stage_1_complete = $true; stage_2_metadata_audit_complete = $true
    v2_cohort_selection_complete = $false; real_data_training_ready = $false
    memory_budget_bytes = 12000000000
    evidence_file = 'data/manifests/v2/source-metadata-evidence.json'
    evidence_sha256 = (Get-FileHash -LiteralPath (Join-Path $manifestDirectory 'source-metadata-evidence.json') -Algorithm SHA256).Hash.ToLowerInvariant()
    configured_companion_unique_match_ids = $all.unique_match_ids
    event_rows_are_not_match_counts = $true
    candidate_counts = $candidateBounds
    arithmetic_remainder_total_if_all_v1_membership_assumptions_hold = $conditionalRemainderTotal
    verified_new_training_match_ids = $null
    authorized_training_v2_matches = 0
    chronology = [ordered]@{
        configured_metadata_earliest_start_ms = $all.earliest_start_ms
        configured_metadata_latest_start_ms = $all.latest_start_ms
        configured_metadata_latest_start_utc = [DateTimeOffset]::FromUnixTimeMilliseconds($all.latest_start_ms).ToString('o')
        v1_holdout_latest_start_ms_from_manifest = $holdoutLatest
        v1_diagnostic_latest_start_ms_from_manifest = $diagnosticLatest
        configured_metadata_matches_strictly_after_v1_holdout_latest = $all.after_v1_holdout_latest
        configured_metadata_matches_strictly_after_latest_v1_observed_start = 0
        inference = 'The single metadata record after the v1 holdout end has the same maximum start timestamp already recorded by the v1 Europe diagnostic cohort; no newer time window is verified in the configured metadata.'
        scope = 'Configured companion metadata only; unconfigured files and enriched event identity coverage are not proven.'
        not_a_blanket_ban_on_historical_v2 = $true
    }
    source_split_assessments = @(
        [ordered]@{split='train_region_americas';v1_overlap='contains development_americas_2000';status='potential_extra_historical_ids_pending_explicit_v2_allowlist';permitted_now='metadata_only'},
        [ordered]@{split='test_region_americas';v1_overlap='diagnostic_americas_test_105';status='keep_diagnostic_role';permitted_now='metadata_only'},
        [ordered]@{split='train_region_asia';v1_overlap='contains diagnostic_asia_105';status='exclude_diagnostic_ids_and_verify_remaining_ids_before_any_admission';permitted_now='metadata_only'},
        [ordered]@{split='test_region_asia';v1_overlap='not_registered_as_a_v1_cohort';status='upstream_test_role_and_id_overlap_require_review';permitted_now='metadata_only'},
        [ordered]@{split='train_region_europe';v1_overlap='contains consumed future_europe_500';status='do_not_bulk_fetch_or_parse_protected_partition';permitted_now='metadata_only'},
        [ordered]@{split='test_region_europe';v1_overlap='contains diagnostic_europe_test_300';status='keep_existing_diagnostic_ids_excluded_from_training';permitted_now='metadata_only'}
    )
    next_source_routes = @(
        [ordered]@{route='historical_expansion';status='conditional';requirements=@('Explicit new-ID allowlist without reopening protected data','Verify event coverage and original split roles','Temporal train/validation/new-holdout design within available dates','Do not claim a later-than-v1 prospective test')},
        [ordered]@{route='fresh_ranked_collection_via_riot_match_v5';status='candidate_not_collected';requirements=@('Authorized API key configured securely','New ranked match IDs and timelines','Source adapter and metadata validation','A later identity-disjoint evaluation window')}
    )
    unresolved = @(
        'Individual unused match IDs, upstream split mapping, quality, and horizon eligibility are not verified.',
        'Three unconfigured metadata files exist; the hosted SQL console disallows direct external file access. Counts and dates are unknown, not additional samples.',
        'A fresh time window beyond the last v1-observed match is not available in the configured companion metadata.',
        'Python interpreter startup and shell networking are restricted in the current executor; installed metadata does not prove executability.',
        'The 12 GB process limiter is not implemented or tested yet (planned stage 4).'
    )
    side_effects = [ordered]@{raw_v1_holdout_opened=$false;event_rows_downloaded=$false;training_performed=$false;model_deserialized=$false;dependencies_installed=$false;v1_roles_changed=$false}
}

$lines = [Collections.Generic.List[string]]::new()
$lines.Add('# Hasil tahap 1 dan 2 — training v2, anggaran 12 GB')
$lines.Add('')
$lines.Add(('Tanggal audit UTC: {0}' -f $inventory.captured_at_utc))
$lines.Add('')
$lines.Add('Tahap 1 selesai. Audit metadata tahap 2 selesai; penetapan cohort nyata v2 masih menunggu verifikasi ID dan pilihan sumber/protokol. Tidak ada training, instalasi dependensi, atau unduhan event pertandingan.')
$lines.Add('')
$lines.Add('## Baseline repository dan artefak')
$lines.Add('')
$lines.Add(('- Commit: {0}' -f $baseline.repository.commit))
$lines.Add(('- Git root: {0}' -f $baseline.repository.git_root))
$lines.Add(('- File v1 terlacak yang dicatat checksum-nya: {0}.' -f $baseline.repository.tracked_files.Count))
$lines.Add(('- Ikatan checksum manifest terverifikasi: {0}; artefak beku terverifikasi: {1}; kegagalan integritas: 0.' -f $baseline.v1.manifest_binding_checks.Count,$baseline.v1.artifact_checks.Count))
$lines.Add('- Model dan bundle hanya di-hash, tidak dideserialisasi. File raw sama sekali tidak dibuka oleh audit baseline.')
$lines.Add('- Status v1 tetap final_holdout_consumed, release_count 1. Manifest, kontrak, model, prediksi, dan laporan v1 tidak diubah.')
$lines.Add('- Perubahan pengguna yang sudah ada: README.md pada direktori portfolio induk; tidak disentuh.')
$lines.Add(('- Ruang disk bebas saat baseline: sekitar {0:N1} GB desimal ({1:N1} GiB).' -f ($baseline.resources.disk_free_bytes / 1e9),($baseline.resources.disk_free_bytes / 1GB)))
$lines.Add('- Sebelas versi dependensi yang diperiksa cocok dengan uv.lock berdasarkan metadata instalasi. Import/runtime belum terbukti: interpreter Python ditolak oleh akses lingkungan.')
$lines.Add('- RAM 31 GB berasal dari informasi pengguna. Pengukuran fisik via CIM tidak tersedia. Pembatas 12 GB belum dipasang; itu pekerjaan tahap 4.')
$lines.Add('')
$lines.Add('## Sumber yang terverifikasi pada tingkat metadata')
$lines.Add('')
$lines.Add('| Sumber | Revision | Hasil audit |')
$lines.Add('| --- | --- | --- |')
$lines.Add(('| GPTilt enriched events | {0} | {1:N0} event, 275 kolom, {2:N3} GB Parquet aktif; bukan jumlah pertandingan |' -f $evidence.events_source.revision,$evidence.events_source.event_rows_total,($evidence.events_source.current_parquet_bytes/1e9)))
$lines.Add(('| GPTilt companion matches | {0} | COUNT(DISTINCT matchId) = 10.002, tanpa ID duplikat lintas tiga view metadata aktif |' -f $evidence.companion_metadata.revision))
$lines.Add(('| GPTilt snapshot 15 menit | {0} | Tidak memenuhi kontrak dua horizon 10/20 menit secara langsung |' -f $evidence.alternatives[0].revision))
$lines.Add(('| GPTilt esports matches | {0} | Metadata kompetisi profesional; populasi dan ketersediaan state 10/20 belum cocok/terverifikasi |' -f $evidence.alternatives[1].revision))
$lines.Add('| Riot Match-V5 | Dokumentasi resmi | Kandidat sumber baru; membutuhkan API key yang sah dan adapter. Belum ada request data pertandingan |')
$lines.Add('')
$lines.Add('Kartu basic/matches mendeskripsikan metadata yang bisa di-join dengan enriched events. Audit ini belum membuktikan cakupan identitas satu-ke-satu pada file event; angka kandidat di bawah bersyarat pada verifikasi tersebut.')
$lines.Add('')
$lines.Add('### Jumlah dan periode indeks metadata')
$lines.Add('')
$lines.Add('| Region | ID unik | Awal UTC | Akhir UTC | Patch |')
$lines.Add('| --- | ---: | --- | --- | --- |')
foreach ($region in $regions) {
    $lines.Add(('| {0} | {1:N0} | {2} | {3} | {4} |' -f $region.region,$region.unique_match_ids,[DateTimeOffset]::FromUnixTimeMilliseconds($region.earliest_start_ms).ToString('yyyy-MM-dd HH:mm:ss.fff'),[DateTimeOffset]::FromUnixTimeMilliseconds($region.latest_start_ms).ToString('yyyy-MM-dd HH:mm:ss.fff'),($region.patches -join ', ')))
}
$lines.Add('')
$lines.Add('Jumlah total 10.002 berasal dari kueri COUNT(DISTINCT matchId), bukan pembagian jumlah event dengan rata-rata event/game. Kueri hanya memilih region, matchId, gameStartTimestamp, dan gameVersion; tidak meminta outcome atau statistik gameplay.')
$lines.Add('')
$lines.Add('### Pengurangan aritmetis terhadap cohort v1')
$lines.Add('')
$lines.Add('| Region | ID metadata | Unit Riot v1 yang sudah terdaftar | Sisa aritmetis bersyarat |')
$lines.Add('| --- | ---: | ---: | ---: |')
foreach ($region in $candidateBounds) {
    $lines.Add(('| {0} | {1:N0} | {2:N0} | {3:N0} |' -f $region.region,$region.configured_metadata_unique_ids,$region.v1_registered_riot_units,$region.arithmetic_remainder_if_v1_ids_are_present_and_disjoint))
}
$lines.Add('')
$lines.Add('Total sisa aritmetis adalah 6.992 HANYA jika seluruh ID cohort Riot v1 ada dan terpisah pada indeks companion ini. Membership individual belum diverifikasi. Ini bukan 6.992 pertandingan training baru yang sudah terbukti, bukan izin training, dan belum dikurangi validation/holdout maupun quality/eligibility. Jumlah training v2 yang diotorisasi saat ini: 0.')
$lines.Add('')
$lines.Add('Diamond 9.879 tidak dikurangkan dari indeks Riot: identitas dan sumbernya berbeda. Americas 300 adalah provenance lama, bukan pool independen baru yang otomatis ditambahkan.')
$lines.Add('')
$lines.Add('### Periode evaluasi dan batas klaim')
$lines.Add('')
$lines.Add('- Akhir waktu pertandingan holdout v1 dari manifest: 2025-05-15T20:43:07.584Z.')
$lines.Add('- Hanya satu record metadata aktif lebih akhir daripada waktu tersebut. Timestamp maksimum record itu sama dengan maksimum cohort Europe diagnostik v1: 2025-05-16T09:51:37.588Z.')
$lines.Add('- Tidak ada record metadata aktif yang lebih akhir daripada pertandingan terakhir yang sudah tercatat pada cohort Riot v1. Karena itu belum ada bukti pool evaluasi prospektif yang lebih baru dari seluruh jendela v1.')
$lines.Add('- Ini tidak melarang rancangan eksperimen historis v2 dengan ID baru dan split waktu yang sah. Rancangan tersebut masih perlu verifikasi ID, cakupan event, peran split asal, dan holdout baru; hasilnya tidak boleh disebut evaluasi pada periode yang lebih baru dari v1.')
$lines.Add('- Metadata basic diperbarui Juli 2025, tetapi itu tidak membuktikan adanya pertandingan Juli. Tanggal pertandingan harus diperiksa langsung dari metadata.')
$lines.Add('- Tiga file matches/train_region_*.parquet ada di Hub namun tidak tercantum pada konfigurasi matches aktif. Hash/ukuran tercatat; jumlah dan periodenya belum terbukti. Konsol SQL menolak akses file eksternal, dan pembatasan itu tidak dilewati.')
$lines.Add('')
$lines.Add('### Schema dan ukuran event')
$lines.Add('')
$lines.Add('- Semua 11 kolom dasar yang diperiksa serta lima keluarga statistik untuk 10 slot tersedia pada schema sumber. Keberadaan kolom bukan bukti setiap nilainya lengkap.')
$lines.Add('- Snapshot yang benar-benar tersedia, game pendek, kepemilikan event, dan kelengkapan per pertandingan baru diaudit pada tahap ekstraksi yang diizinkan.')
$lines.Add('- Ukuran Parquet aktif 2,382 GB dan perkiraan representasi Arrow 2,655 GB tidak sama dengan peak RAM pandas/training. Nilai Hub usedStorage juga mencakup penyimpanan repository/history, bukan ukuran unduhan aktif.')
$lines.Add('')
$lines.Add('| Split event | Baris event | Parquet aktif (byte) | Jumlah file |')
$lines.Add('| --- | ---: | ---: | ---: |')
foreach ($split in $evidence.events_source.splits) {
    $lines.Add(('| {0} | {1:N0} | {2:N0} | {3} |' -f $split.split,$split.event_rows,$split.parquet_bytes,$split.files))
}
$lines.Add('')
$lines.Add('## Lokasi v2')
$lines.Add('')
$lines.Add('- Dibuat sekarang: data/manifests/v2 untuk inventaris dan bukti metadata; reports/training-v2 untuk laporan; dua helper audit PowerShell di scripts/.')
$lines.Add('- Tetap usulan: kontrak model-input-v2, fitur data/processed/v2, serta checkpoint/profil/model artifacts/training-v2/<run-id>. Belum ada dataset event atau model baru di lokasi itu.')
$lines.Add('')
$lines.Add('## Kendala nyata dan langkah berikutnya')
$lines.Add('')
$lines.Add('1. Pilih jalur sumber untuk protokol tahap 3: ekspansi historis bersyarat, atau pengumpulan ranked+timeline baru melalui Riot untuk jendela yang lebih baru.')
$lines.Add('2. Verifikasi allowlist ID dan pemisahan cohort sebelum event dibaca. Jangan mengambil utuh partisi train_region_europe yang mengandung holdout v1.')
$lines.Add('3. Perbaiki akses interpreter pada lingkungan pelaksanaan sebelum tahap implementasi/profiling Python. .venv ada, tetapi uv trampoline gagal memulai interpreter karena akses ditolak; audit ini tidak memasang ulang dependensi atau mengubah izin.')
$lines.Add('4. Akses HTTPS dari shell juga ditolak. Browser berhasil membaca metadata publik; kemampuan itu bukan bukti bahwa worker akuisisi Python dapat mengunduh data. Konektivitas worker harus diverifikasi kemudian.')
$lines.Add('5. Tetapkan dan uji pembatas memori pada tahap 4 sebelum profiling data nyata. Tidak ada klaim 12 GB sudah ditegakkan saat ini.')
$lines.Add('')
$lines.Add('Pekerjaan dihentikan pada batas tahap 1 dan 2 sesuai instruksi pengguna. Tahap 3–12 belum dijalankan.')
$lines.Add('')
$lines.Add('## Bukti yang dapat dibaca ulang')
$lines.Add('')
$lines.Add('- data/manifests/v2/baseline-inventory.json: checksum, status repo, versi, resource, dan artefak v1.')
$lines.Add('- data/manifests/v2/source-metadata-evidence.json: URL, revision, SQL, hasil agregat, schema, ukuran, serta batas verifikasi.')
$lines.Add('- data/manifests/v2/source-inventory.json: interpretasi kandidat, status admission, dan rute sumber berikutnya.')
$lines.Add('- [Hub event metadata](https://huggingface.co/api/datasets/gptilt/lol-ultimate-events-challenger-10m) dan [ukuran event](https://datasets-server.huggingface.co/size?dataset=gptilt%2Flol-ultimate-events-challenger-10m).')
$lines.Add('- [Hub companion metadata](https://huggingface.co/api/datasets/gptilt/lol-basic-matches-challenger-10k) dan [konsol metadata](https://huggingface.co/datasets/gptilt/lol-basic-matches-challenger-10k/viewer/matches/region_americas).')
$lines.Add('- [Riot Developer Portal](https://developer.riotgames.com/docs/portal) dan [Match-V5](https://developer.riotgames.com/apis#match-v5/GET_getTimeline).')

New-Item -ItemType Directory -Path $reportDirectory -Force | Out-Null
foreach ($item in @(
    @{path=$inventoryPath;content=(($inventory | ConvertTo-Json -Depth 25) + "`n")},
    @{path=$reportPath;content=(($lines -join "`n") + "`n")}
)) {
    $stream = [IO.File]::Open($item.path, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write)
    try { $bytes = [Text.UTF8Encoding]::new($false).GetBytes($item.content); $stream.Write($bytes,0,$bytes.Length) }
    finally { $stream.Dispose() }
}
[ordered]@{status=$inventory.status;unique_metadata_ids=$all.unique_match_ids;conditional_arithmetic_remainder=$inventory.arithmetic_remainder_total_if_all_v1_membership_assumptions_hold;authorized_training_matches=0;report='reports/training-v2/stage-1-2-audit.md';raw_holdout_opened=$false} | ConvertTo-Json
