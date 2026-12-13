Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$script:ProjectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
Import-Module (Join-Path $PSScriptRoot 'TrainingV2.Protocol.psm1') -Force

function Import-V2JobInterop {
    if (-not ('LolAnalytics.TrainingV2.WindowsMemoryJob' -as [type])) {
        Add-Type -Path (Join-Path $PSScriptRoot 'windows/V2MemoryJob.cs')
    }
}

function Get-V2SupervisorMutexName {
    $bytes=[Text.Encoding]::UTF8.GetBytes($script:ProjectRoot.ToLowerInvariant())
    $hash=[Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($bytes))
    return 'Local\LolAnalyticsTrainingV2-'+$hash.Substring(0,24)
}

function Write-V2FreshJson([string]$Path,[object]$Value) {
    $stream = [IO.File]::Open($Path,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write)
    try { $bytes=[Text.UTF8Encoding]::new($false).GetBytes((($Value | ConvertTo-Json -Depth 12)+"`n"));$stream.Write($bytes,0,$bytes.Length) }
    finally { $stream.Dispose() }
}

function Set-V2Control([string]$Path,[string]$Action,[string]$Reason) {
    $temporary = $Path + '.' + [guid]::NewGuid().ToString('N') + '.tmp'
    Write-V2FreshJson $temporary ([ordered]@{requested_action=$Action;reason=$Reason;requested_at_utc=[DateTimeOffset]::UtcNow.ToString('o')})
    [IO.File]::Move($temporary,$Path,$true)
}

function Invoke-V2MemorySupervisor {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)][string]$Executable,
        [Parameter(Mandatory)][string[]]$Arguments,
        [Parameter(Mandatory)][string]$OutputDirectory,
        [ValidateSet('synthetic_resource_test','synthetic_pipeline_test','synthetic_stage7_audit','real_pipeline','frozen_artifact_report')][string]$Purpose='real_pipeline',
        [string]$CohortKey='',
        [string]$EnrollmentManifest='',
        [long]$BudgetBytes=0,[long]$ReserveBytes=0,[long]$SoftBytes=0,[long]$StopBytes=0,
        [ValidateRange(0,1000)][int]$PollMilliseconds=0,
        [ValidateRange(0,60)][int]$GraceSeconds=0,
        [ValidateRange(-1,86400)][int]$TimeoutSeconds=-1
    )
    $bundle = Get-V2ProtocolBundle
    if ($Purpose -eq 'real_pipeline') {
        if (-not $CohortKey) { throw 'A verified enrolled cohort key is required before any real worker starts' }
        Assert-V2RealDataAdmission -CohortKey $CohortKey -Operation 'run_pipeline' -EnrollmentManifest $EnrollmentManifest
    }
    $outputRoot = [IO.Path]::GetFullPath($OutputDirectory)
    $allowedOutput = [IO.Path]::GetFullPath((Join-Path $script:ProjectRoot 'artifacts/training-v2'))
    if (-not $outputRoot.StartsWith($allowedOutput + [IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)) { throw 'Supervisor outputs must stay below artifacts/training-v2' }
    if (Test-Path -LiteralPath $outputRoot) { throw 'Supervisor refuses an existing run directory' }
    $controlPath = Join-Path $outputRoot 'control.json'
    if ($Purpose -in @('synthetic_resource_test','synthetic_pipeline_test','synthetic_stage7_audit')) {
        $expectedExecutable = [IO.Path]::GetFullPath((Join-Path $PSHOME 'pwsh.exe'))
        $fixtureName=switch($Purpose){'synthetic_pipeline_test'{'tests/fixtures/v2_pipeline_worker.ps1'} 'synthetic_stage7_audit'{'tests/fixtures/v2_stage7_worker.ps1'} default{'tests/fixtures/v2_memory_worker.ps1'}}
        $expectedFixture = [IO.Path]::GetFullPath((Join-Path $script:ProjectRoot $fixtureName))
        if ([IO.Path]::GetFullPath($Executable) -ine $expectedExecutable -or $Arguments.Count -lt 7 -or
            ($Arguments[0..3] -join '|') -ine '-NoLogo|-NoProfile|-NonInteractive|-File' -or
            [IO.Path]::GetFullPath($Arguments[4]) -ine $expectedFixture) { throw 'Synthetic mode only launches the fixed resource fixture via PowerShell -File' }
        $seenParameters = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
        $allowedParameters=switch($Purpose){'synthetic_pipeline_test'{@('-ResultDirectory','-ControlPath','-ResumePipelineDirectory')} 'synthetic_stage7_audit'{@('-ResultDirectory','-ControlPath')} default{@('-Mode','-ResultDirectory','-TargetMiB','-ChunkMiB','-DelayMilliseconds','-LingerSeconds','-ControlPath')}}
        for ($index=5;$index -lt $Arguments.Count;$index+=2) {
            if ($index+1 -ge $Arguments.Count -or $Arguments[$index] -notin $allowedParameters -or
                -not $seenParameters.Add($Arguments[$index])) { throw 'Invalid or duplicate synthetic fixture argument' }
            if ($Arguments[$index] -eq '-ResultDirectory' -and [IO.Path]::GetFullPath($Arguments[$index+1]) -ine (Join-Path $outputRoot 'worker')) { throw 'Fixture output directory must belong to this run' }
            if ($Arguments[$index] -eq '-ControlPath' -and [IO.Path]::GetFullPath($Arguments[$index+1]) -ine $controlPath) { throw 'Fixture control path must belong to this run' }
            if ($Arguments[$index] -eq '-ResumePipelineDirectory' -and -not [IO.Path]::GetFullPath($Arguments[$index+1]).StartsWith($allowedOutput+[IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)) { throw 'Resume pipeline directory must stay below artifacts/training-v2' }
        }
        if (-not $seenParameters.Contains('-ResultDirectory')) { throw 'Fixture result directory is required' }
        if ($Purpose -in @('synthetic_pipeline_test','synthetic_stage7_audit') -and -not $seenParameters.Contains('-ControlPath')) { throw 'Pipeline/audit fixture requires the supervisor control path' }
    }
    if ($Purpose -eq 'frozen_artifact_report') {
        $expectedWorker=[IO.Path]::GetFullPath((Join-Path $script:ProjectRoot 'scripts/finalize_training_v2_worker.ps1'))
        if ([IO.Path]::GetFullPath($Executable) -ine [IO.Path]::GetFullPath((Join-Path $PSHOME 'pwsh.exe')) -or
            $Arguments.Count -lt 17 -or ($Arguments[0..3] -join '|') -ine '-NoLogo|-NoProfile|-NonInteractive|-File' -or
            [IO.Path]::GetFullPath($Arguments[4]) -ine $expectedWorker) { throw 'Artifact report mode only launches the fixed finalization worker' }
        $expectedNames=@('-ResultDirectory','-ControlPath','-RunDirectory','-AuditDirectory','-ProtocolEvidence','-MemoryEvidence')
        $seen=[Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
        for($index=5;$index -lt $Arguments.Count;$index+=2){
            if($index+1 -ge $Arguments.Count -or $Arguments[$index] -notin $expectedNames -or -not $seen.Add($Arguments[$index])){throw 'Invalid artifact report argument'}
            $value=[IO.Path]::GetFullPath($Arguments[$index+1])
            if(-not $value.StartsWith($allowedOutput+[IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)){throw 'Artifact report inputs must stay below artifacts/training-v2'}
            if($Arguments[$index] -eq '-ResultDirectory' -and $value -ine (Join-Path $outputRoot 'worker')){throw 'Artifact report output must belong to this run'}
            if($Arguments[$index] -eq '-ControlPath' -and $value -ine $controlPath){throw 'Artifact report control must belong to this run'}
        }
        if($seen.Count -ne $expectedNames.Count){throw 'Artifact report requires every fixed evidence argument'}
    }

    $config = $bundle.Memory
    if ($BudgetBytes -eq 0) { $BudgetBytes=[long]$config.total_budget_bytes }
    if ($BudgetBytes -le 0 -or $BudgetBytes -gt [long]$config.total_budget_bytes) { throw 'Budget must be positive and cannot exceed 12 GB' }
    if ($ReserveBytes -eq 0) { $ReserveBytes=[Math]::Min([long]$config.supervisor_reserve_bytes,[long]($BudgetBytes/4)) }
    if ($ReserveBytes -le 0 -or $ReserveBytes -ge $BudgetBytes) { throw 'Supervisor reserve must be positive and smaller than the total budget' }
    $requestedJobLimit = $BudgetBytes-$ReserveBytes
    $jobLimit = $requestedJobLimit
    if ($SoftBytes -eq 0) { $SoftBytes=[long]([decimal]$BudgetBytes*[decimal]$config.soft_total_private_bytes/[decimal]$config.total_budget_bytes) }
    if ($StopBytes -eq 0) { $StopBytes=[long]([decimal]$BudgetBytes*[decimal]$config.stop_total_private_bytes/[decimal]$config.total_budget_bytes) }
    if ($SoftBytes -le 0 -or $SoftBytes -ge $StopBytes -or $StopBytes -ge $BudgetBytes) { throw 'Require 0 < soft < stop < total budget' }
    if ($PollMilliseconds -eq 0) { $PollMilliseconds=[int]$config.poll_interval_ms }
    if ($PollMilliseconds -lt 20) { throw 'Monitoring interval must be at least 20 ms' }
    if ($GraceSeconds -eq 0) { $GraceSeconds=[int]$config.checkpoint_grace_seconds }
    if ($TimeoutSeconds -eq -1) { $TimeoutSeconds=[int]$config.timeout_seconds }

    Import-V2JobInterop
    $supervisorMutex=[Threading.Mutex]::new($false,(Get-V2SupervisorMutexName))
    $mutexOwned=$false
    try { $mutexOwned=$supervisorMutex.WaitOne(0) }
    catch [Threading.AbandonedMutexException] { $mutexOwned=$true }
    if (-not $mutexOwned) { $supervisorMutex.Dispose();throw 'Another v2 heavy-worker supervisor already owns this project budget' }
    $writer = $null; $job = $null; $lastSnapshot = $null
    $stopwatch = [Diagnostics.Stopwatch]::StartNew()
    $observedIds = [Collections.Generic.HashSet[int]]::new()
    $status='setup_failed';$failure=$null;$softSignalled=$false;$stopSignalled=$false;$stopAt=0.0
    $forcedReason=$null;$maxJobMemoryCounter=0L;$maxWorkerPrivate=0L;$maxPrivate=0L;$maxWorkingSet=0L;$maxSupervisorPrivate=0L;$maxProcesses=0
    $assignedBeforeResume=$false;$workerResumed=$false;$rootProcessId=0;$totalAssigned=0
    try {
        New-Item -ItemType Directory -Path $outputRoot -Force | Out-Null
        $sampleStream = [IO.File]::Open((Join-Path $outputRoot 'resource-samples.jsonl'),[IO.FileMode]::CreateNew,[IO.FileAccess]::Write)
        $writer = [IO.StreamWriter]::new($sampleStream,[Text.UTF8Encoding]::new($false));$writer.AutoFlush=$true
        $self = [Diagnostics.Process]::GetCurrentProcess();$self.Refresh()
        if ($self.PrivateMemorySize64 -ge $ReserveBytes) { throw 'Supervisor already exceeds its reserved memory; worker was not started' }
        $job = [LolAnalytics.TrainingV2.WindowsMemoryJob]::new([ulong]$jobLimit)
        $jobLimit=[long]$job.LimitBytes
        $environmentNames = @($config.thread_environment.PSObject.Properties | ForEach-Object Name)
        $environmentValues = @($environmentNames | ForEach-Object { [string]$config.thread_environment.$_ })
        $job.Start([IO.Path]::GetFullPath($Executable),$Arguments,$script:ProjectRoot,[string[]]$environmentNames,[string[]]$environmentValues)
        $assignedBeforeResume=$job.AssignedBeforeResume;$workerResumed=$job.WorkerResumed;$rootProcessId=$job.RootProcessId
        $status='running'
        while ($true) {
            $lastSnapshot=$job.Snapshot();$self.Refresh()
            $selfPrivate=[long]$self.PrivateMemorySize64
            $totalPrivate=[long]$lastSnapshot.PrivateBytes+$selfPrivate
            $totalWorkingSet=[long]$lastSnapshot.WorkingSetBytes+[long]$self.WorkingSet64
            # Working-set sums can double-count shared pages; using the maximum
            # is deliberately conservative for the user's RAM budget.
            $budgetLoad=[Math]::Max($totalPrivate,$totalWorkingSet)
            foreach ($processId in $lastSnapshot.ProcessIds) { $null=$observedIds.Add($processId) }
            $maxJobMemoryCounter=[Math]::Max($maxJobMemoryCounter,[long]$lastSnapshot.KernelPeakJobMemoryBytes)
            $maxWorkerPrivate=[Math]::Max($maxWorkerPrivate,[long]$lastSnapshot.PrivateBytes)
            $maxPrivate=[Math]::Max($maxPrivate,$totalPrivate);$maxWorkingSet=[Math]::Max($maxWorkingSet,$totalWorkingSet)
            $maxSupervisorPrivate=[Math]::Max($maxSupervisorPrivate,$selfPrivate)
            $maxProcesses=[Math]::Max($maxProcesses,$lastSnapshot.ProcessIds.Count);$totalAssigned=$lastSnapshot.TotalAssignedProcesses
            $writer.WriteLine(([ordered]@{elapsed_seconds=$stopwatch.Elapsed.TotalSeconds;worker_process_ids=$lastSnapshot.ProcessIds;worker_private_bytes=$lastSnapshot.PrivateBytes;worker_working_set_bytes=$lastSnapshot.WorkingSetBytes;kernel_peak_job_memory_bytes=$lastSnapshot.KernelPeakJobMemoryBytes;supervisor_private_bytes=$selfPrivate;supervisor_working_set_bytes=$self.WorkingSet64;total_private_bytes=$totalPrivate;total_working_set_bytes=$totalWorkingSet} | ConvertTo-Json -Compress -Depth 4))
            if ($lastSnapshot.ProcessIds.Count -eq 0) {
                if ($stopSignalled) { $status='stop_request_completed' }
                elseif ($lastSnapshot.RootExitCode -eq 0) { $status='completed' }
                else { $status='worker_exit_nonzero' }
                break
            }
            if ($TimeoutSeconds -gt 0 -and $stopwatch.Elapsed.TotalSeconds -ge $TimeoutSeconds) {
                $forcedReason='timeout';$status='timeout_terminated';$job.Terminate(87);break
            }
            if (-not $softSignalled -and $budgetLoad -ge $SoftBytes) {
                Set-V2Control $controlPath 'reduce_batch' 'soft_memory_threshold'
                $softSignalled=$true
            }
            if (-not $stopSignalled -and ($budgetLoad -ge $StopBytes -or $selfPrivate -ge [long]($ReserveBytes*0.90))) {
                Set-V2Control $controlPath 'checkpoint_and_stop' 'critical_memory_threshold_or_supervisor_reserve'
                $stopSignalled=$true;$stopAt=$stopwatch.Elapsed.TotalSeconds
            }
            if ($stopSignalled -and ($stopwatch.Elapsed.TotalSeconds-$stopAt) -ge $GraceSeconds) {
                $forcedReason='checkpoint_grace_expired';$status='terminated_after_stop_grace';$job.Terminate(86);break
            }
            Start-Sleep -Milliseconds $PollMilliseconds
        }
        if ($forcedReason) {
            $cleanupTimer=[Diagnostics.Stopwatch]::StartNew()
            do {
                $lastSnapshot=$job.Snapshot()
                $maxJobMemoryCounter=[Math]::Max($maxJobMemoryCounter,[long]$lastSnapshot.KernelPeakJobMemoryBytes)
                if ($lastSnapshot.ProcessIds.Count -eq 0) { break }
                if ($cleanupTimer.Elapsed.TotalSeconds -ge 5) { throw 'Job still has active processes after termination' }
                Start-Sleep -Milliseconds 50
            } while ($true)
        }
    } catch {
        $failure=$_.Exception.Message
        $status=if ($workerResumed) { 'supervision_failed' } else { 'setup_failed' }
        if ($job) {
            try { $job.Terminate(91);Start-Sleep -Milliseconds 100;$lastSnapshot=$job.Snapshot() } catch { }
        }
    } finally {
        if ($writer) { $writer.Dispose() }
        if ($job) { $job.Dispose() }
        if ($mutexOwned) { $supervisorMutex.ReleaseMutex() }
        $supervisorMutex.Dispose()
    }
    $summary=[ordered]@{
        schema_version=1;purpose=$Purpose;status=$status;failure=$failure
        started_at_utc=[DateTimeOffset]::UtcNow.AddSeconds(-$stopwatch.Elapsed.TotalSeconds).ToString('o')
        duration_seconds=$stopwatch.Elapsed.TotalSeconds
        total_budget_bytes=$BudgetBytes;supervisor_reserve_bytes=$ReserveBytes;worker_job_limit_bytes=$jobLimit
        soft_threshold_bytes=$SoftBytes;stop_threshold_bytes=$StopBytes;poll_interval_ms=$PollMilliseconds;checkpoint_grace_seconds=$GraceSeconds
        requested_worker_job_limit_bytes=$requestedJobLimit;page_alignment_reduction_bytes=$requestedJobLimit-$jobLimit
        assigned_before_resume=$assignedBeforeResume;worker_resumed=$workerResumed;root_process_id=$rootProcessId
        root_exit_code=if ($lastSnapshot) { $lastSnapshot.RootExitCode } else { $null }
        observed_worker_process_ids=@($observedIds);total_assigned_processes=$totalAssigned;max_concurrent_worker_processes=$maxProcesses
        active_worker_processes_at_end=if ($lastSnapshot) { $lastSnapshot.ProcessIds.Count } else { $null }
        kernel_peak_job_memory_bytes=$maxJobMemoryCounter;peak_worker_private_bytes_sampled=$maxWorkerPrivate
        peak_total_private_bytes_sampled=$maxPrivate;peak_total_working_set_bytes_sampled=$maxWorkingSet
        peak_supervisor_private_bytes_sampled=$maxSupervisorPrivate
        native_job_limit_verified=$assignedBeforeResume
        sampled_worker_private_within_limit=if ($workerResumed) { $maxWorkerPrivate -le $jobLimit } else { $null }
        kernel_peak_counter_exceeds_configured_limit=if ($workerResumed) { $maxJobMemoryCounter -gt $jobLimit } else { $null }
        soft_signal_sent=$softSignalled;stop_signal_sent=$stopSignalled;forced_termination_reason=$forcedReason
        checkpoint_completion_verified=$false;cooperative_checkpoint_note='Supervisor records resource control only; inspect worker-specific evidence for transactional checkpoint and resume verification'
        process_arguments_logged=$false;environment_values_logged=$false
        parallel_heavy_runs_prevented='per-project named Windows mutex'
        soft_control_counter='maximum of sampled total private bytes and total working-set bytes; working-set sums can double-count shared pages'
        memory_counter_note='Kernel limit is job committed memory. PeakJobMemoryUsed is recorded separately: tests observed this counter exceed the cap around a denied commit; it is not used as proof of successful allocation. Private/working-set samples are not an atomic historical peak. Supervisor reserve is monitored, not separately OS-capped.'
        real_data_admitted=($Purpose -eq 'real_pipeline');model_training_performed=if($Purpose -in @('synthetic_stage7_audit','real_pipeline')){$null}else{$false};synthetic_test_fits_possible=($Purpose -eq 'synthetic_stage7_audit');real_model_training_performed=if($Purpose -eq 'real_pipeline'){$null}else{$false};raw_data_opened_by_supervisor=$false
        output_directory=$outputRoot
    }
    Write-V2FreshJson (Join-Path $outputRoot 'run-summary.json') $summary
    return [pscustomobject]$summary
}

Export-ModuleMember -Function Invoke-V2MemorySupervisor,Import-V2JobInterop,Get-V2SupervisorMutexName
