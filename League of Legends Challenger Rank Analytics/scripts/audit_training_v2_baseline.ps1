<#
Inventory v1 evidence without opening raw datasets or deserializing models.
Writes a new audit file only; refuses to replace an existing baseline.
#>
[CmdletBinding()]
param([string]$Output = 'data/manifests/v2/baseline-inventory.json')

$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$rawRoot = [IO.Path]::GetFullPath((Join-Path $projectRoot 'data/raw'))

function Get-AuditPath([string]$Relative) {
    $path = [IO.Path]::GetFullPath((Join-Path $projectRoot $Relative))
    if (-not $path.StartsWith($projectRoot + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase) -or
        $path.Equals($rawRoot, [StringComparison]::OrdinalIgnoreCase) -or
        $path.StartsWith($rawRoot + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
        throw "Audit refuses an external or raw-data path: $Relative"
    }
    return $path
}

function Get-AuditHash([string]$Relative) {
    return (Get-FileHash -LiteralPath (Get-AuditPath $Relative) -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Read-AuditJson([string]$Relative) {
    return Get-Content -Raw -LiteralPath (Get-AuditPath $Relative) | ConvertFrom-Json
}

function Get-GitText([string[]]$Arguments) {
    $result = & git -C $projectRoot @Arguments
    if ($LASTEXITCODE -ne 0) { throw "git failed: $Arguments" }
    return ($result -join "`n")
}

$outputPath = Get-AuditPath $Output
if (Test-Path -LiteralPath $outputPath) { throw 'Refusing to overwrite an existing baseline inventory' }
$policy = Read-AuditJson 'data/manifests/cohort-policy-v1.json'
$final = Read-AuditJson 'data/manifests/final-results-v1.json'
if ($final.status -ne 'final_holdout_consumed' -or $final.release_count -ne 1 -or -not $final.holdout.consumed) {
    throw 'Unexpected v1 final state'
}

$tracked = (Get-GitText @('ls-files', '-z', '--', '.')) -split '\x00' | Where-Object { $_ }
$protectedFiles = @(foreach ($relative in ($tracked | Sort-Object)) {
    $path = Get-AuditPath $relative
    [ordered]@{ path = $relative; bytes = (Get-Item -LiteralPath $path).Length; sha256 = Get-AuditHash $relative }
})

$bindings = @(foreach ($cohort in $policy.cohorts.PSObject.Properties) {
    [ordered]@{ path = $cohort.Value.manifest.path; expected_sha256 = $cohort.Value.manifest.sha256 }
})
$finalSources = [ordered]@{
    holdout_release_manifest_sha256 = 'future-holdout-release-v1.json'
    holdout_release_started_manifest_sha256 = 'future-holdout-release-started-v1.json'
    inference_manifest_sha256 = 'inference-bundles-v1.json'
    calibration_manifest_sha256 = 'calibration-v1.json'
    final_model_manifest_sha256 = 'final-models-2000.json'
}
foreach ($key in $finalSources.Keys) {
    $bindings += [ordered]@{ path = 'data/manifests/' + $finalSources[$key]; expected_sha256 = $final.evidence.source_manifests.$key }
}
$bindingChecks = @(foreach ($record in $bindings) {
    $actual = Get-AuditHash $record.path
    [ordered]@{ path = $record.path; expected_sha256 = $record.expected_sha256; actual_sha256 = $actual; passed = $actual -ceq $record.expected_sha256 }
})

$artifacts = @($final.generated_report_artifact, $final.paired_comparison.prediction_artifact)
foreach ($model in $final.models.PSObject.Properties) {
    foreach ($key in @('base_model_artifact', 'inference_bundle_artifact', 'prediction_artifact')) {
        $artifacts += $model.Value.$key
    }
}
$artifactChecks = @(foreach ($record in $artifacts) {
    $path = Get-AuditPath $record.path
    $exists = Test-Path -LiteralPath $path -PathType Leaf
    $actualHash = if ($exists) { Get-AuditHash $record.path } else { $null }
    $actualBytes = if ($exists) { (Get-Item -LiteralPath $path).Length } else { $null }
    [ordered]@{
        path = $record.path; exists = $exists
        expected_bytes = $record.bytes; actual_bytes = $actualBytes
        expected_sha256 = $record.sha256; actual_sha256 = $actualHash
        passed = ($actualHash -ceq $record.sha256 -and $actualBytes -eq $record.bytes)
        content_parsed = $false
    }
})

$locked = @{}
$lockText = Get-Content -Raw -LiteralPath (Get-AuditPath 'uv.lock')
foreach ($match in [regex]::Matches($lockText, '(?m)^name = "([^"]+)"\r?\nversion = "([^"]+)"')) {
    $locked[$match.Groups[1].Value] = $match.Groups[2].Value
}
$installed = @{}
foreach ($directory in (Get-ChildItem -LiteralPath (Join-Path $projectRoot '.venv/Lib/site-packages') -Directory -Filter '*.dist-info')) {
    $metadataPath = Join-Path $directory.FullName 'METADATA'
    if (-not (Test-Path -LiteralPath $metadataPath)) { continue }
    $header = Get-Content -LiteralPath $metadataPath -TotalCount 8
    $nameLine = $header | Where-Object { $_ -match '^Name: ' } | Select-Object -First 1
    $versionLine = $header | Where-Object { $_ -match '^Version: ' } | Select-Object -First 1
    if ($nameLine -and $versionLine) {
        $name = ($nameLine.Substring(6).ToLowerInvariant() -replace '_', '-')
        $installed[$name] = $versionLine.Substring(9)
    }
}
$dependencies = @(foreach ($name in @('lol-challenger-analytics','numpy','pandas','pyarrow','scikit-learn','scipy','joblib','datasets','huggingface-hub','pytest','psutil')) {
    [ordered]@{
        name = $name; locked = $locked[$name]; installed_metadata = $installed[$name]
        matches_lock = if ($locked.ContainsKey($name)) { $locked[$name] -ceq $installed[$name] } else { $null }
    }
})
$drive = Get-PSDrive -Name ([IO.Path]::GetPathRoot($projectRoot).Substring(0,1))
$memory = try {
    $os = Get-CimInstance -ClassName Win32_OperatingSystem
    [ordered]@{ total_physical_bytes = [long]$os.TotalVisibleMemorySize * 1024; available_physical_bytes = [long]$os.FreePhysicalMemory * 1024; scope = 'execution_host_snapshot_not_training_profile' }
} catch { [ordered]@{ status = 'unavailable'; reason = $_.Exception.Message } }
$previous = Read-AuditJson 'data/manifests/europe-future-500.json'
$cohorts = @(foreach ($cohort in $policy.cohorts.PSObject.Properties) {
    [ordered]@{
        key = $cohort.Name; role = $cohort.Value.role; units = $cohort.Value.units
        unit_name = $cohort.Value.unit_name; manifest = $cohort.Value.manifest.path
        raw_path_from_manifest = $cohort.Value.raw_file.path
        raw_file_accessed = $false; training_v2_authorized = $false
    }
})
$failed = @($bindingChecks + $artifactChecks | Where-Object { -not $_.passed })
$inventory = [ordered]@{
    schema_version = 1; audit_kind = 'training_v2_stage_1_baseline'
    captured_at_utc = [DateTimeOffset]::UtcNow.ToString('o')
    status = if ($failed.Count -eq 0) { 'complete' } else { 'integrity_issues' }
    repository = [ordered]@{
        project_root = $projectRoot; git_root = Get-GitText @('rev-parse','--show-toplevel')
        commit = Get-GitText @('rev-parse','HEAD'); branch = Get-GitText @('branch','--show-current')
        working_tree_status_at_capture = @((Get-GitText @('status','--short')) -split "`n" | Where-Object { $_ })
        preexisting_user_change_observed_before_audit = @(' M ../README.md')
        tracked_files = $protectedFiles
    }
    runtime = [ordered]@{
        powershell = $PSVersionTable.PSVersion.ToString()
        python_environment = Get-Content -Raw -LiteralPath (Join-Path $projectRoot '.venv/pyvenv.cfg')
        python_execution_verified = $false
        python_execution_blocker = 'venv uv trampoline cannot spawn interpreter: permission denied; base interpreter path access denied'
        dependencies = $dependencies
    }
    resources = [ordered]@{
        disk_free_bytes = [long]$drive.Free; disk_used_bytes = [long]$drive.Used
        memory_snapshot = $memory; budget_bytes = 12000000000; memory_limiter_installed = $false
    }
    v1 = [ordered]@{
        status = $final.status; release_count = $final.release_count
        immutability_policy = $final.immutability_policy; cohorts = $cohorts
        holdout_period_from_manifest_only = $previous.holdout.time_range_utc
        manifest_binding_checks = $bindingChecks; artifact_checks = $artifactChecks
    }
    v2_output_locations = [ordered]@{
        audit_manifests = 'data/manifests/v2'; feature_contract_proposed = 'data/contracts/model-input-v2.json'
        features_proposed = 'data/processed/v2/features'; checkpoints_proposed = 'artifacts/training-v2/<run-id>/checkpoints'
        profiles_proposed = 'artifacts/training-v2/<run-id>/profiles'; models_proposed = 'artifacts/training-v2/<run-id>/models'
        reports = 'reports/training-v2'
    }
    side_effects = [ordered]@{
        raw_files_opened = $false; raw_holdout_opened = $false; model_deserialization_performed = $false
        training_performed = $false; event_download_performed = $false; dependencies_installed = $false
    }
}
$parentDirectory = Split-Path -Parent $outputPath
New-Item -ItemType Directory -Path $parentDirectory -Force | Out-Null
$serialized = ($inventory | ConvertTo-Json -Depth 25) + "`n"
$stream = [IO.File]::Open($outputPath, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write)
try {
    $bytes = [Text.UTF8Encoding]::new($false).GetBytes($serialized)
    $stream.Write($bytes, 0, $bytes.Length)
} finally { $stream.Dispose() }
[ordered]@{
    status = $inventory.status; output = $Output; tracked_files_hashed = $protectedFiles.Count
    manifest_bindings_checked = $bindingChecks.Count; frozen_artifacts_checked = $artifactChecks.Count
    integrity_failures = $failed.Count; disk_free_bytes = [long]$drive.Free
    raw_holdout_opened = $false; training_performed = $false
} | ConvertTo-Json
if ($failed.Count -gt 0) { exit 1 }
