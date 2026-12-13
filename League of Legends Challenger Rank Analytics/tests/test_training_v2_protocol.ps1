<# Native protocol tests, independent of the unavailable Python interpreter. #>
[CmdletBinding()]
param()
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$codeBindings=@('scripts/TrainingV2.Protocol.psm1','scripts/freeze_training_v2_protocol.ps1','tests/test_training_v2_protocol.ps1' | ForEach-Object {[ordered]@{path=$_;sha256=(Get-FileHash -LiteralPath (Join-Path $projectRoot $_) -Algorithm SHA256).Hash.ToLowerInvariant()}})
Import-Module (Join-Path $projectRoot 'scripts/TrainingV2.Protocol.psm1') -Force
$checks=[Collections.Generic.List[object]]::new()
function Assert-Protocol([bool]$Condition,[string]$Name) {
    if (-not $Condition) { throw ('Protocol assertion failed: '+$Name) }
    $checks.Add([ordered]@{name=$Name;passed=$true})
}
function Assert-ProtocolReject([scriptblock]$Action,[string]$Name) {
    $rejected=$false
    try { & $Action | Out-Null } catch { $rejected=$true }
    Assert-Protocol $rejected $Name
}
$bundle=Get-V2ProtocolBundle
Assert-Protocol ($bundle.Contract.models.early_10m.required_features.Count -eq 14 -and $bundle.Contract.models.mid_20m.required_features.Count -eq 28) 'separate_14_and_28_feature_horizons'
Assert-Protocol (-not @($bundle.Contract.models.early_10m.required_features | Where-Object { $_ -match '_20$|^win$|^matchId$|duration' }).Count) 'early_inputs_exclude_future_and_outcome_metadata'
Assert-Protocol ($bundle.Memory.total_budget_bytes -eq 12000000000 -and $bundle.Memory.worker_job_limit_bytes+$bundle.Memory.supervisor_reserve_bytes -eq 12000000000) 'worker_plus_supervisor_budget_is_12_decimal_GB'
Assert-Protocol (-not $bundle.Admission.real_data_access_allowed -and $bundle.Admission.enrolled_real_cohorts.Count -eq 0) 'no_implicit_real_data_admission'
$metadata=@(0..999 | ForEach-Object { [pscustomobject]@{matchId=('synthetic-{0:D4}' -f $_);gameStartTimestamp=1742000000000L+$_*1000L;region='fixture';gameVersion='DEMO'} })
$split=Get-V2TemporalSplit -Metadata @($metadata[999..0])
Assert-Protocol ($split.train_ids.Count -eq 700 -and $split.validation_ids.Count -eq 150 -and $split.holdout_ids.Count -eq 150) 'deterministic_70_15_15_split_from_unsorted_metadata'
$modeMetadata=@([pscustomobject]@{matchId='mode-metadata';gameStartTimestamp=1742000000000L;queueId=420;mapId=11;gameMode='CLASSIC'})+@($metadata[1..999])
Assert-Protocol ((Get-V2TemporalSplit -Metadata $modeMetadata).metadata_count -eq 1000) 'population_metadata_columns_accepted_without_outcomes'
Assert-Protocol (-not $split.training_authorized) 'splitting_metadata_does_not_authorize_training'
Assert-Protocol ($split.validation_boundary_ms -eq 1742000700000L -and $split.holdout_boundary_ms -eq 1742000850000L) 'rank_boundaries_use_exact_integer_percentages'
$tied=@(0..999 | ForEach-Object {
    $time=if ($_ -ge 690 -and $_ -le 710) { 1742000700000L } elseif ($_ -ge 840 -and $_ -le 860) { 1742000850000L } else { 1742000000000L+$_*1000L }
    [pscustomobject]@{matchId=('tied-{0:D4}' -f $_);gameStartTimestamp=$time}
})
$tiedSplit=Get-V2TemporalSplit -Metadata $tied
$allIds=@($tiedSplit.train_ids)+@($tiedSplit.validation_ids)+@($tiedSplit.holdout_ids)
Assert-Protocol (($allIds | Select-Object -Unique).Count -eq 1000) 'timestamp_ties_preserve_disjoint_complete_membership'
Assert-Protocol ($tiedSplit.train_ids.Count -eq 690 -and $tiedSplit.validation_ids.Count -eq 150 -and $tiedSplit.holdout_ids.Count -eq 160) 'all_boundary_ties_move_to_later_partition'
$duplicate=@($metadata)+@($metadata[0])
Assert-ProtocolReject {Get-V2TemporalSplit -Metadata $duplicate} 'duplicate_match_identity_rejected'
$withOutcome=@([pscustomobject]@{matchId='bad-label';gameStartTimestamp=1742000000000L;winningTeam=100})+@($metadata[1..999])
Assert-ProtocolReject {Get-V2TemporalSplit -Metadata $withOutcome} 'outcome_columns_rejected_by_splitter'
$badTime=@([pscustomobject]@{matchId='bad-time';gameStartTimestamp=1742000000L})+@($metadata[1..999])
Assert-ProtocolReject {Get-V2TemporalSplit -Metadata $badTime} 'seconds_instead_of_epoch_milliseconds_rejected'
$sameTime=@(0..9 | ForEach-Object { [pscustomobject]@{matchId=('same-'+$_);gameStartTimestamp=1742000000000L} })
Assert-ProtocolReject {Get-V2TemporalSplit -Metadata $sameTime} 'empty_partitions_from_timestamp_ties_rejected'
Assert-ProtocolReject {Assert-V2RealDataAdmission -CohortKey 'future_europe_500' -Operation 'fit_base_model'} 'v1_holdout_role_not_overridden'
Assert-ProtocolReject {Assert-V2RealDataAdmission -CohortKey 'not-enrolled' -Operation 'fit_base_model'} 'unknown_real_cohort_rejected'
$freezePath=Join-Path $projectRoot 'data/manifests/v2/protocol-freeze.json'
$before=(Get-FileHash -LiteralPath $freezePath -Algorithm SHA256).Hash
$null=& (Join-Path $projectRoot 'scripts/freeze_training_v2_protocol.ps1')
Assert-Protocol ((Get-FileHash -LiteralPath $freezePath -Algorithm SHA256).Hash -ceq $before) 'freeze_verification_is_idempotent_and_does_not_rewrite'
$outputDirectory=Join-Path $projectRoot ('artifacts/training-v2/protocol-tests-'+[guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $outputDirectory -Force | Out-Null
foreach($binding in $codeBindings){if((Get-FileHash -LiteralPath (Join-Path $projectRoot $binding.path) -Algorithm SHA256).Hash.ToLowerInvariant() -cne $binding.sha256){throw 'Protocol code changed during testing'}}
$result=[ordered]@{status='passed';checks_passed=$checks.Count;checks=@($checks);code_bindings=$codeBindings;tested_at_utc=[DateTimeOffset]::UtcNow.ToString('o');synthetic_metadata_only=$true;real_training_performed=$false;raw_holdout_opened=$false}
$result | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $outputDirectory 'protocol-tests.json') -Encoding utf8
[ordered]@{status='passed';checks_passed=$checks.Count;output=$outputDirectory} | ConvertTo-Json
