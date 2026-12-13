<# Freeze the v2 planning rules; no raw data, model fitting, or source enrollment. #>
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$freezePath = Join-Path $projectRoot 'data/manifests/v2/protocol-freeze.json'
if (Test-Path -LiteralPath $freezePath) {
    Import-Module (Join-Path $PSScriptRoot 'TrainingV2.Protocol.psm1') -Force
    $verified = Get-V2ProtocolBundle
    [ordered]@{status='existing_freeze_verified';frozen_at_utc=$verified.Freeze.frozen_at_utc;real_training_ready=$false} | ConvertTo-Json
    return
}
$paths = @('data/manifests/v2/experiment-protocol.json','data/manifests/v2/source-admission-policy.json','data/manifests/v2/memory-budget.json','data/contracts/model-input-v2.json')
$evidencePaths = @('data/manifests/v2/baseline-inventory.json','data/manifests/v2/source-inventory.json','data/manifests/v2/source-metadata-evidence.json','data/manifests/cohort-policy-v1.json','data/manifests/final-results-v1.json','data/contracts/model-input-v1.json','data/sample/events.jsonl')
$protocol = Get-Content -Raw -LiteralPath (Join-Path $projectRoot $paths[0]) | ConvertFrom-Json
$admission = Get-Content -Raw -LiteralPath (Join-Path $projectRoot $paths[1]) | ConvertFrom-Json
$memory = Get-Content -Raw -LiteralPath (Join-Path $projectRoot $paths[2]) | ConvertFrom-Json
$contract = Get-Content -Raw -LiteralPath (Join-Path $projectRoot $paths[3]) | ConvertFrom-Json
if ($admission.real_data_access_allowed -or $admission.real_model_fit_allowed -or $admission.enrolled_real_cohorts.Count -ne 0) { throw 'No real-data enrollment may be implied by preparation' }
if ($memory.total_budget_bytes -ne 12000000000 -or ($memory.worker_job_limit_bytes + $memory.supervisor_reserve_bytes) -ne $memory.total_budget_bytes) { throw 'Invalid memory budget' }
if (-not ($memory.normal_total_private_target_bytes -lt $memory.soft_total_private_bytes -and $memory.soft_total_private_bytes -lt $memory.stop_total_private_bytes -and $memory.stop_total_private_bytes -lt $memory.total_budget_bytes)) { throw 'Memory thresholds are not ordered' }
if ($contract.models.early_10m.required_features.Count -ne 14 -or $contract.models.mid_20m.required_features.Count -ne 28) { throw 'Unexpected horizon feature counts' }
if (($protocol.split.percentages.train + $protocol.split.percentages.validation + $protocol.split.percentages.holdout) -ne 100) { throw 'Split percentages must sum to 100' }
if ([Math]::Abs(($protocol.split.ratios.train + $protocol.split.ratios.validation + $protocol.split.ratios.holdout) - 1.0) -gt 1e-12) { throw 'Split ratios must sum to one' }
$bindings = @(foreach ($path in $paths) { [ordered]@{path=$path;sha256=(Get-FileHash -LiteralPath (Join-Path $projectRoot $path) -Algorithm SHA256).Hash.ToLowerInvariant()} })
$evidence = @(foreach ($path in $evidencePaths) { [ordered]@{path=$path;sha256=(Get-FileHash -LiteralPath (Join-Path $projectRoot $path) -Algorithm SHA256).Hash.ToLowerInvariant()} })
$freeze = [ordered]@{
    schema_version=1;status='frozen_rules_pending_real_cohort_enrollment';frozen_at_utc=[DateTimeOffset]::UtcNow.ToString('o')
    files=$bindings;evidence_bindings=$evidence;actual_cohort_membership_frozen=$false;real_data_training_ready=$false
    v1_evidence_unchanged=$true;raw_v1_holdout_accessed=$false;training_performed=$false
}
$serialized = ($freeze | ConvertTo-Json -Depth 10) + "`n"
$stream = [IO.File]::Open($freezePath,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write)
try { $bytes=[Text.UTF8Encoding]::new($false).GetBytes($serialized);$stream.Write($bytes,0,$bytes.Length) } finally { $stream.Dispose() }
Import-Module (Join-Path $PSScriptRoot 'TrainingV2.Protocol.psm1') -Force
$null = Get-V2ProtocolBundle
[ordered]@{status=$freeze.status;files_frozen=$bindings.Count;evidence_bindings=$evidence.Count;real_training_ready=$false} | ConvertTo-Json
