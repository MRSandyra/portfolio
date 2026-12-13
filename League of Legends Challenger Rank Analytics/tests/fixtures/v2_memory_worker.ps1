<# Synthetic memory/descendant fixture. Never reads match data or trains a model. #>
[CmdletBinding()]
param(
    [ValidateSet('normal','allocate','child','cooperative','linger','orphan')][string]$Mode='normal',
    [Parameter(Mandatory)][string]$ResultDirectory,
    [string]$ControlPath='',
    [ValidateRange(1,1024)][int]$TargetMiB=32,
    [ValidateRange(1,64)][int]$ChunkMiB=8,
    [ValidateRange(0,1000)][int]$DelayMilliseconds=30,
    [ValidateRange(1,120)][int]$LingerSeconds=30
)
$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
$allowedRoot = [IO.Path]::GetFullPath((Join-Path $projectRoot 'artifacts/training-v2'))
$resultRoot = [IO.Path]::GetFullPath($ResultDirectory)
if (-not $resultRoot.StartsWith($allowedRoot + [IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)) { throw 'Synthetic fixture outputs must stay in artifacts/training-v2' }
New-Item -ItemType Directory -Path $resultRoot -Force | Out-Null
$resultPath = Join-Path $resultRoot 'worker-result.json'
$startedPath = Join-Path $resultRoot 'worker-started.json'
if ((Test-Path -LiteralPath $resultPath) -or (Test-Path -LiteralPath $startedPath)) { throw 'Fixture output already exists' }
function Write-FixtureJson([string]$Path,[object]$Value) {
    $temporary=$Path+'.tmp'
    $stream = [IO.File]::Open($temporary,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write)
    try { $bytes=[Text.UTF8Encoding]::new($false).GetBytes(($Value | ConvertTo-Json -Depth 8));$stream.Write($bytes,0,$bytes.Length) } finally { $stream.Dispose() }
    [IO.File]::Move($temporary,$Path,$false)
}
Write-FixtureJson $startedPath ([ordered]@{synthetic=$true;mode=$Mode;worker_pid=$PID;started_at_utc=[DateTimeOffset]::UtcNow.ToString('o')})
Add-Type -Path (Join-Path $PSScriptRoot 'V2MemoryAllocation.cs')
$allocation = [V2SyntheticAllocation]::new()
$exitCode = 0
$result = [ordered]@{synthetic=$true;mode=$Mode;worker_pid=$PID;status='completed';allocation_denied=$false;allocated_bytes=0;child_pid=$null;child_exit_code=$null;checkpoint_written=$false;reduce_batch_observed=$false;omp_threads=$env:OMP_NUM_THREADS;openblas_threads=$env:OPENBLAS_NUM_THREADS;training_performed=$false;raw_data_opened=$false}
try {
    if ($Mode -eq 'linger') {
        Start-Sleep -Seconds $LingerSeconds
    } elseif ($Mode -in @('child','orphan')) {
        if ($Mode -eq 'child' -and -not $allocation.Allocate(96MB)) { throw 'Fixture parent allocation unexpectedly failed' }
        $childDirectory = Join-Path $resultRoot 'child'
        $start = [Diagnostics.ProcessStartInfo]::new()
        $start.FileName = Join-Path $PSHOME 'pwsh.exe'
        $start.UseShellExecute = $false; $start.CreateNoWindow = $true; $start.WindowStyle = [Diagnostics.ProcessWindowStyle]::Hidden
        $childMode = if ($Mode -eq 'child') { 'allocate' } else { 'linger' }
        foreach ($argument in @('-NoLogo','-NoProfile','-NonInteractive','-File',$PSCommandPath,'-Mode',$childMode,'-ResultDirectory',$childDirectory,'-TargetMiB',[string]$TargetMiB,'-ChunkMiB',[string]$ChunkMiB,'-DelayMilliseconds',[string]$DelayMilliseconds,'-LingerSeconds',[string]$LingerSeconds)) { $start.ArgumentList.Add($argument) }
        $child = [Diagnostics.Process]::Start($start)
        try {
            $result.child_pid = $child.Id
            if ($Mode -eq 'child') { $child.WaitForExit();$result.child_exit_code=$child.ExitCode;$exitCode=$child.ExitCode }
            else { $result.status='root_exited_with_descendant_running' }
        } finally { $child.Dispose() }
    } else {
        $targetBytes = [long]$TargetMiB * 1MB
        $chunkBytes = [long]$ChunkMiB * 1MB
        while ($allocation.AllocatedBytes -lt $targetBytes) {
            if ($Mode -eq 'cooperative' -and $ControlPath -and (Test-Path -LiteralPath $ControlPath)) {
                $control = Get-Content -Raw -LiteralPath $ControlPath | ConvertFrom-Json
                if ($control.requested_action -eq 'reduce_batch' -and -not $result.reduce_batch_observed) {
                    $result.reduce_batch_observed=$true;$chunkBytes=[Math]::Max(1MB,[long]($chunkBytes/2))
                }
                if ($control.requested_action -eq 'checkpoint_and_stop') {
                    Write-FixtureJson (Join-Path $resultRoot 'synthetic-checkpoint.json') ([ordered]@{synthetic=$true;checkpoint_kind='memory_test_only';allocated_bytes=$allocation.AllocatedBytes;pipeline_resume_supported=$false})
                    $result.checkpoint_written=$true;$result.status='checkpointed_stop';break
                }
            }
            $next = [Math]::Min($chunkBytes,$targetBytes-$allocation.AllocatedBytes)
            if (-not $allocation.Allocate($next)) {
                $result.allocation_denied=$true;$result.status='allocation_denied';$result.native_error=$allocation.LastNativeError;$exitCode=42;break
            }
            if ($DelayMilliseconds -gt 0) { Start-Sleep -Milliseconds $DelayMilliseconds }
        }
        if ($Mode -eq 'normal') { Start-Sleep -Milliseconds 250 }
    }
} catch {
    $result.status='fixture_error';$result.error=$_.Exception.Message;$exitCode=90
} finally {
    $result.allocated_bytes=$allocation.AllocatedBytes
    $result.private_commit_before_last_attempt_bytes=$allocation.PrivateCommitBeforeLastAttempt
    $result.private_commit_after_last_attempt_bytes=$allocation.PrivateCommitAfterLastAttempt
    $result.last_requested_bytes=$allocation.LastRequestedBytes
    $allocation.Dispose()
    $result.finished_at_utc=[DateTimeOffset]::UtcNow.ToString('o')
    Write-FixtureJson $resultPath $result
}
exit $exitCode
