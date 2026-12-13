Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$script:ProjectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))

function Get-V2ProtocolBundle {
    [CmdletBinding()]
    param()
    $freezePath = Join-Path $script:ProjectRoot 'data/manifests/v2/protocol-freeze.json'
    if (-not (Test-Path -LiteralPath $freezePath)) { throw 'V2 protocol is not frozen' }
    $freeze = Get-Content -Raw -LiteralPath $freezePath | ConvertFrom-Json
    foreach ($record in @($freeze.files) + @($freeze.evidence_bindings)) {
        $path = [IO.Path]::GetFullPath((Join-Path $script:ProjectRoot $record.path))
        $rawRoot = Join-Path $script:ProjectRoot 'data/raw'
        if (-not $path.StartsWith($script:ProjectRoot + [IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase) -or
            $path.StartsWith($rawRoot + [IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)) {
            throw 'Protocol binding points outside project evidence or into raw data'
        }
        $actual = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($actual -cne $record.sha256) { throw ('Frozen protocol evidence changed: ' + $record.path) }
    }
    $base = Join-Path $script:ProjectRoot 'data/manifests/v2'
    return [pscustomobject]@{
        Freeze = $freeze
        Protocol = Get-Content -Raw -LiteralPath (Join-Path $base 'experiment-protocol.json') | ConvertFrom-Json
        Admission = Get-Content -Raw -LiteralPath (Join-Path $base 'source-admission-policy.json') | ConvertFrom-Json
        Memory = Get-Content -Raw -LiteralPath (Join-Path $base 'memory-budget.json') | ConvertFrom-Json
        Contract = Get-Content -Raw -LiteralPath (Join-Path $script:ProjectRoot 'data/contracts/model-input-v2.json') | ConvertFrom-Json
    }
}

function Assert-V2RealDataAdmission {
    [CmdletBinding()]
    param([Parameter(Mandatory)][string]$CohortKey,[Parameter(Mandatory)][string]$Operation,[string]$EnrollmentManifest='')
    $bundle = Get-V2ProtocolBundle
    if ($CohortKey -in $bundle.Admission.excluded_v1_cohort_keys) { throw 'V1 cohort remains excluded from the v2 workflow' }
    if ($EnrollmentManifest) {
        $python = Join-Path $script:ProjectRoot '.venv/Scripts/python.exe'
        $verification = & $python -m lol_analytics.training_v2.enrollment --verify ([IO.Path]::GetFullPath($EnrollmentManifest)) --cohort-key $CohortKey --operation $Operation 2>&1
        if ($LASTEXITCODE -ne 0) { throw ('Separate enrollment verification failed: '+($verification -join ' ')) }
        return
    }
    if (-not $bundle.Admission.real_data_access_allowed -or -not $bundle.Admission.real_model_fit_allowed -or
        $bundle.Admission.enrolled_real_cohorts.Count -eq 0) {
        throw 'No real v2 cohort enrolled; source access and real training are blocked before file loading'
    }
    # Enrollment is a later workflow. Never make this preparation guard permissive by toggling flags.
    throw 'Real-data enrollment verifier is not implemented; access remains blocked'
}

function Get-V2TemporalSplit {
    [CmdletBinding()]
    param([Parameter(Mandatory)][object[]]$Metadata)
    $bundle = Get-V2ProtocolBundle
    if ($Metadata.Count -lt 3) { throw 'At least three metadata records are required' }
    $allowed = @('matchId','gameStartTimestamp','gameVersion','region','source_id','source_revision','upstream_split','gameDuration','queueId','mapId','gameMode')
    $ids = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
    foreach ($record in $Metadata) {
        foreach ($property in $record.PSObject.Properties.Name) {
            if ($property -notin $allowed) { throw ('Non-metadata field in temporal split: ' + $property) }
        }
        if ([string]::IsNullOrWhiteSpace([string]$record.matchId) -or -not $ids.Add([string]$record.matchId)) { throw 'Empty or duplicate matchId' }
        $timestamp = 0L
        if (-not [long]::TryParse([string]$record.gameStartTimestamp,[ref]$timestamp) -or $timestamp -lt 1000000000000 -or $timestamp -gt 9999999999999) {
            throw 'Invalid Unix epoch-millisecond timestamp'
        }
    }
    $ordered = @($Metadata | Sort-Object @{Expression={[long]$_.gameStartTimestamp}}, @{Expression={[string]$_.matchId}})
    # Integer percentages avoid binary-float rounding at exact rank boundaries.
    $trainPercent = [decimal]$bundle.Protocol.split.percentages.train
    $validationPercent = [decimal]$bundle.Protocol.split.percentages.validation
    $validationIndex = [int][decimal]::Floor($trainPercent * $ordered.Count / 100)
    $holdoutIndex = [int][decimal]::Floor(($trainPercent + $validationPercent) * $ordered.Count / 100)
    $validationBoundary = [long]$ordered[$validationIndex].gameStartTimestamp
    $holdoutBoundary = [long]$ordered[$holdoutIndex].gameStartTimestamp
    $train = @($ordered | Where-Object { [long]$_.gameStartTimestamp -lt $validationBoundary })
    $validation = @($ordered | Where-Object { [long]$_.gameStartTimestamp -ge $validationBoundary -and [long]$_.gameStartTimestamp -lt $holdoutBoundary })
    $holdout = @($ordered | Where-Object { [long]$_.gameStartTimestamp -ge $holdoutBoundary })
    if ($train.Count -eq 0 -or $validation.Count -eq 0 -or $holdout.Count -eq 0) { throw 'Timestamp ties leave an empty temporal partition' }
    return [pscustomobject]@{
        train_ids = @($train | ForEach-Object matchId)
        validation_ids = @($validation | ForEach-Object matchId)
        holdout_ids = @($holdout | ForEach-Object matchId)
        validation_boundary_ms = $validationBoundary
        holdout_boundary_ms = $holdoutBoundary
        metadata_count = $ordered.Count
        training_authorized = $false
        note = 'Metadata partitioning only; actual enrollment, eligibility, and class checks remain required'
    }
}

Export-ModuleMember -Function Get-V2ProtocolBundle,Assert-V2RealDataAdmission,Get-V2TemporalSplit
