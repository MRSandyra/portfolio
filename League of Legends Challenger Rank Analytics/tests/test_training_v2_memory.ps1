<# Windows Job Object integration tests. Largest stress job is 384 MiB, not 12 GB. #>
[CmdletBinding()]
param()
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$codeBindings=@('scripts/TrainingV2.Protocol.psm1','scripts/TrainingV2.Memory.psm1','scripts/windows/V2MemoryJob.cs','tests/test_training_v2_memory.ps1','tests/fixtures/v2_memory_worker.ps1','tests/fixtures/V2MemoryAllocation.cs','tests/fixtures/V2NamedMutexHolder.cs' | ForEach-Object {[ordered]@{path=$_;sha256=(Get-FileHash -LiteralPath (Join-Path $projectRoot $_) -Algorithm SHA256).Hash.ToLowerInvariant()}})
Import-Module (Join-Path $projectRoot 'scripts/TrainingV2.Memory.psm1') -Force
$testRoot=Join-Path $projectRoot ('artifacts/training-v2/memory-tests-'+[guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $testRoot -Force | Out-Null
$fixture=Join-Path $projectRoot 'tests/fixtures/v2_memory_worker.ps1'
$executable=Join-Path $PSHOME 'pwsh.exe'
$checks=[Collections.Generic.List[object]]::new()
$runs=[Collections.Generic.List[object]]::new()
function Assert-Memory([bool]$Condition,[string]$Name) {
    if (-not $Condition) { throw ('Memory assertion failed: '+$Name) }
    $checks.Add([ordered]@{name=$Name;passed=$true})
}
function New-FixtureArguments([string]$RunRoot,[string]$Mode,[int]$TargetMiB=32) {
    return [string[]]@('-NoLogo','-NoProfile','-NonInteractive','-File',$fixture,'-Mode',$Mode,'-ResultDirectory',(Join-Path $RunRoot 'worker'),'-TargetMiB',[string]$TargetMiB,'-ChunkMiB','32','-DelayMilliseconds','30','-LingerSeconds','30','-ControlPath',(Join-Path $RunRoot 'control.json'))
}
function Run-MemoryCase([string]$Name,[string]$Mode,[int]$TargetMiB=32,[hashtable]$Overrides=@{}) {
    $runRoot=Join-Path $testRoot $Name
    $parameters=@{
        Executable=$executable;Arguments=(New-FixtureArguments $runRoot $Mode $TargetMiB)
        OutputDirectory=$runRoot;Purpose='synthetic_resource_test'
        BudgetBytes=1073741824L;ReserveBytes=671088640L;SoftBytes=1071741824L;StopBytes=1072741824L
        PollMilliseconds=50;TimeoutSeconds=20;GraceSeconds=2
    }
    foreach ($key in $Overrides.Keys) { $parameters[$key]=$Overrides[$key] }
    $summary=Invoke-V2MemorySupervisor @parameters
    if ($summary.status -in @('setup_failed','supervision_failed')) { throw ('Case '+$Name+' failed: '+$summary.failure) }
    $runs.Add($summary)
    Assert-Memory ($summary.assigned_before_resume -and $summary.worker_resumed) ($Name+'_assigned_before_worker_execution')
    Assert-Memory ($summary.native_job_limit_verified -and $summary.active_worker_processes_at_end -eq 0) ($Name+'_native_limit_installed_and_cleanup')
    return $summary
}

$normal=Run-MemoryCase 'default-budget' 'normal' 16 @{BudgetBytes=0L;ReserveBytes=0L;SoftBytes=0L;StopBytes=0L}
Assert-Memory ($normal.status -eq 'completed' -and $normal.root_exit_code -eq 0 -and $normal.worker_job_limit_bytes -le 11000000000L -and $normal.worker_job_limit_bytes+$normal.supervisor_reserve_bytes -le 12000000000L) 'default_12_GB_budget_uses_11_GB_job_plus_supervisor_reserve'
Assert-Memory ($normal.soft_threshold_bytes -eq 10000000000L -and $normal.stop_threshold_bytes -eq 11000000000L) 'default_control_thresholds_match_frozen_10_GB_and_11_GB_rules'
$normalWorker=Get-Content -Raw -LiteralPath (Join-Path $normal.output_directory 'worker/worker-result.json') | ConvertFrom-Json
Assert-Memory ($normalWorker.omp_threads -eq '1' -and $normalWorker.openblas_threads -eq '1') 'thread_limits_applied_to_worker_environment'
Assert-Memory ($normalWorker.synthetic -and -not $normalWorker.training_performed -and -not $normalWorker.raw_data_opened) 'fixture_performs_no_training_or_raw_data_access'

$hard=Run-MemoryCase 'hard-limit' 'allocate' 1024
$hardWorker=Get-Content -Raw -LiteralPath (Join-Path $hard.output_directory 'worker/worker-result.json') | ConvertFrom-Json
Assert-Memory ($hardWorker.allocation_denied -and $hard.root_exit_code -eq 42 -and $hardWorker.native_error -ne 0) 'kernel_rejects_allocation_without_cooperative_worker'
Assert-Memory ($hardWorker.private_commit_after_last_attempt_bytes -le $hardWorker.private_commit_before_last_attempt_bytes) 'denied_commit_does_not_increase_worker_private_commit'
Assert-Memory ($hard.peak_worker_private_bytes_sampled -gt $hard.worker_job_limit_bytes-64MB) 'hard_limit_exercised_near_configured_commit_cap'

$child=Run-MemoryCase 'shared-child-limit' 'child' 1024
$parentResult=Get-Content -Raw -LiteralPath (Join-Path $child.output_directory 'worker/worker-result.json') | ConvertFrom-Json
$childResult=Get-Content -Raw -LiteralPath (Join-Path $child.output_directory 'worker/child/worker-result.json') | ConvertFrom-Json
Assert-Memory ($parentResult.child_pid -in $child.observed_worker_process_ids -and $child.total_assigned_processes -ge 2) 'descendant_is_in_same_monitored_job'
Assert-Memory ($childResult.allocation_denied -and $parentResult.child_exit_code -eq 42) 'parent_and_child_share_one_commit_limit'
Assert-Memory ($childResult.private_commit_after_last_attempt_bytes -le $childResult.private_commit_before_last_attempt_bytes -and $childResult.allocated_bytes -lt $hardWorker.allocated_bytes-64MB) 'parent_commit_reduces_child_capacity_and_failed_commit_is_not_retained'

$cooperative=Run-MemoryCase 'cooperative-stop' 'cooperative' 512 @{SoftBytes=471859200L;StopBytes=576716800L;GraceSeconds=3}
$cooperativeResult=Get-Content -Raw -LiteralPath (Join-Path $cooperative.output_directory 'worker/worker-result.json') | ConvertFrom-Json
Assert-Memory ($cooperative.soft_signal_sent -and $cooperative.stop_signal_sent -and $cooperative.status -eq 'stop_request_completed') 'soft_and_critical_control_signals_delivered'
Assert-Memory ($cooperativeResult.reduce_batch_observed -and $cooperativeResult.checkpoint_written -and $cooperativeResult.status -eq 'checkpointed_stop') 'cooperative_fixture_checkpoints_and_stops'
$checkpoint=Get-Content -Raw -LiteralPath (Join-Path $cooperative.output_directory 'worker/synthetic-checkpoint.json') | ConvertFrom-Json
Assert-Memory ($checkpoint.synthetic -and -not $checkpoint.pipeline_resume_supported) 'resource_checkpoint_is_not_misrepresented_as_pipeline_resume'

$forced=Run-MemoryCase 'noncooperative-grace' 'linger' 32 @{SoftBytes=125829120L;StopBytes=157286400L;GraceSeconds=1}
Assert-Memory ($forced.status -eq 'terminated_after_stop_grace' -and $forced.forced_termination_reason -eq 'checkpoint_grace_expired') 'noncooperative_worker_terminated_after_grace'

$orphan=Run-MemoryCase 'orphan-timeout' 'orphan' 32 @{TimeoutSeconds=3}
$orphanRoot=Get-Content -Raw -LiteralPath (Join-Path $orphan.output_directory 'worker/worker-result.json') | ConvertFrom-Json
Assert-Memory ($orphan.status -eq 'timeout_terminated' -and $orphanRoot.child_pid -in $orphan.observed_worker_process_ids -and $orphan.root_exit_code -eq 0) 'supervisor_waits_for_descendant_after_root_exits'

# Close the only job handle while a descendant is still alive: kernel cleanup must win.
$closeRoot=Join-Path $testRoot 'kill-on-close'
New-Item -ItemType Directory -Path $closeRoot -Force | Out-Null
Import-V2JobInterop
$nativeJob=[LolAnalytics.TrainingV2.WindowsMemoryJob]::new(402653184)
$closeIds=@();$closeChildId=0;$closeSnapshot=$null
try {
    $nativeJob.Start($executable,(New-FixtureArguments $closeRoot 'orphan' 32),$projectRoot,[string[]]@('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS'),[string[]]@('1','1'))
    $timer=[Diagnostics.Stopwatch]::StartNew()
    do {
        $closeSnapshot=$nativeJob.Snapshot()
        $rootResultPath=Join-Path $closeRoot 'worker/worker-result.json'
        if (Test-Path -LiteralPath $rootResultPath) {
            $rootResult=Get-Content -Raw -LiteralPath $rootResultPath | ConvertFrom-Json
            if ($rootResult.child_pid -in $closeSnapshot.ProcessIds) { $closeChildId=[int]$rootResult.child_pid;$closeIds=@($closeSnapshot.ProcessIds);break }
        }
        if ($timer.Elapsed.TotalSeconds -gt 8) { throw 'Kill-on-close fixture did not expose descendant' }
        Start-Sleep -Milliseconds 50
    } while ($true)
} finally { $nativeJob.Dispose() }
$cleanupTimer=[Diagnostics.Stopwatch]::StartNew()
do {
    $alive=@(foreach ($processId in $closeIds) { try { $process=[Diagnostics.Process]::GetProcessById($processId);try { if (-not $process.HasExited) { $processId } } finally { $process.Dispose() } } catch [ArgumentException] { } })
    if ($alive.Count -eq 0) { break }
    if ($cleanupTimer.Elapsed.TotalSeconds -gt 5) { throw 'Job close left a fixture descendant alive' }
    Start-Sleep -Milliseconds 50
} while ($true)
Assert-Memory ($closeChildId -gt 0 -and $alive.Count -eq 0) 'closing_job_handle_kills_remaining_descendants'

foreach ($negative in @('invalid-budget','real-data-gate','untrusted-worker','existing-output','pipeline-untrusted-worker','pipeline-resume-outside-v2','pipeline-missing-control','audit-untrusted-worker','audit-missing-control','audit-extra-parameter','report-untrusted-worker','report-input-outside-v2')) {
    $negativeRoot=Join-Path $testRoot $negative
    $parameters=@{Executable=$executable;Arguments=(New-FixtureArguments $negativeRoot 'normal' 16);OutputDirectory=$negativeRoot;Purpose='synthetic_resource_test';BudgetBytes=536870912L;ReserveBytes=134217728L}
    switch ($negative) {
        'invalid-budget' { $parameters.BudgetBytes=13000000000L }
        'real-data-gate' { $parameters.Purpose='real_pipeline';$parameters.CohortKey='unregistered-v2' }
        'untrusted-worker' { $parameters.Arguments[4]=Join-Path $projectRoot 'scripts/audit_training_v2_baseline.ps1' }
        'existing-output' { $parameters.OutputDirectory=$normal.output_directory }
        'pipeline-untrusted-worker' { $parameters.Purpose='synthetic_pipeline_test' }
        'pipeline-resume-outside-v2' {
            $parameters.Purpose='synthetic_pipeline_test'
            $parameters.Arguments=@('-NoLogo','-NoProfile','-NonInteractive','-File',(Join-Path $projectRoot 'tests/fixtures/v2_pipeline_worker.ps1'),'-ResultDirectory',(Join-Path $negativeRoot 'worker'),'-ControlPath',(Join-Path $negativeRoot 'control.json'),'-ResumePipelineDirectory',(Join-Path $projectRoot 'data/raw'))
        }
        'pipeline-missing-control' {
            $parameters.Purpose='synthetic_pipeline_test'
            $parameters.Arguments=@('-NoLogo','-NoProfile','-NonInteractive','-File',(Join-Path $projectRoot 'tests/fixtures/v2_pipeline_worker.ps1'),'-ResultDirectory',(Join-Path $negativeRoot 'worker'))
        }
        'audit-untrusted-worker' { $parameters.Purpose='synthetic_stage7_audit' }
        'audit-missing-control' {
            $parameters.Purpose='synthetic_stage7_audit'
            $parameters.Arguments=@('-NoLogo','-NoProfile','-NonInteractive','-File',(Join-Path $projectRoot 'tests/fixtures/v2_stage7_worker.ps1'),'-ResultDirectory',(Join-Path $negativeRoot 'worker'))
        }
        'report-untrusted-worker' { $parameters.Purpose='frozen_artifact_report' }
        'report-input-outside-v2' {
            $parameters.Purpose='frozen_artifact_report'
            $parameters.Arguments=@('-NoLogo','-NoProfile','-NonInteractive','-File',(Join-Path $projectRoot 'scripts/finalize_training_v2_worker.ps1'),'-ResultDirectory',(Join-Path $negativeRoot 'worker'),'-ControlPath',(Join-Path $negativeRoot 'control.json'),'-RunDirectory',(Join-Path $projectRoot 'data/raw'),'-AuditDirectory',(Join-Path $negativeRoot 'audit'),'-ProtocolEvidence',(Join-Path $negativeRoot 'protocol.json'),'-MemoryEvidence',(Join-Path $negativeRoot 'memory.json'))
        }
        'audit-extra-parameter' {
            $parameters.Purpose='synthetic_stage7_audit'
            $parameters.Arguments=@('-NoLogo','-NoProfile','-NonInteractive','-File',(Join-Path $projectRoot 'tests/fixtures/v2_stage7_worker.ps1'),'-ResultDirectory',(Join-Path $negativeRoot 'worker'),'-ControlPath',(Join-Path $negativeRoot 'control.json'),'-Mode','normal')
        }
    }
    $rejected=$false
    try { Invoke-V2MemorySupervisor @parameters | Out-Null } catch { $rejected=$true }
    Assert-Memory $rejected ($negative+'_fails_before_worker_start')
    if ($negative -ne 'existing-output') { Assert-Memory (-not (Test-Path -LiteralPath $negativeRoot)) ($negative+'_creates_no_run_directory') }
}

if (-not ('V2NamedMutexHolder' -as [type])) { Add-Type -Path (Join-Path $PSScriptRoot 'fixtures/V2NamedMutexHolder.cs') }
$heldBudget=[V2NamedMutexHolder]::new((Get-V2SupervisorMutexName))
$concurrentRoot=Join-Path $testRoot 'concurrent-budget'
try {
    $rejected=$false
    try { Invoke-V2MemorySupervisor -Executable $executable -Arguments (New-FixtureArguments $concurrentRoot 'normal' 16) -OutputDirectory $concurrentRoot -Purpose synthetic_resource_test | Out-Null }
    catch { if ($_.Exception.Message -like '*already owns this project budget*') { $rejected=$true } else { throw } }
    Assert-Memory $rejected 'concurrent_heavy_run_rejected_by_named_mutex'
    Assert-Memory (-not (Test-Path -LiteralPath $concurrentRoot)) 'concurrent_rejection_starts_no_worker_and_creates_no_output'
} finally { $heldBudget.Dispose() }

foreach($binding in $codeBindings){if((Get-FileHash -LiteralPath (Join-Path $projectRoot $binding.path) -Algorithm SHA256).Hash.ToLowerInvariant() -cne $binding.sha256){throw 'Memory supervisor code changed during testing'}}
$result=[ordered]@{
    schema_version=1;status='passed';checks_passed=$checks.Count;checks=$checks.ToArray();runs=$runs.ToArray()
    tested_at_utc=[DateTimeOffset]::UtcNow.ToString('o');maximum_stress_job_limit_bytes=402653184
    largest_sampled_worker_private_bytes=($runs | Measure-Object -Property peak_worker_private_bytes_sampled -Maximum).Maximum
    largest_kernel_peak_job_memory_counter=($runs | Measure-Object -Property kernel_peak_job_memory_bytes -Maximum).Maximum
    kill_on_close=[ordered]@{child_pid=$closeChildId;observed_ids=$closeIds;all_terminated=$true}
    full_12_GB_allocation_stress_performed=$false;default_configuration_installation_tested=$true
    real_training_performed=$false;raw_holdout_opened=$false
    code_bindings=$codeBindings
}
$result | ConvertTo-Json -Depth 14 | Set-Content -LiteralPath (Join-Path $testRoot 'memory-tests.json') -Encoding utf8
[ordered]@{status='passed';checks_passed=$checks.Count;largest_sampled_worker_private_bytes=$result.largest_sampled_worker_private_bytes;output=$testRoot} | ConvertTo-Json
