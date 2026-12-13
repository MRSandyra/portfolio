[CmdletBinding()]
param([Parameter(Mandatory)][ValidateSet('bootstrap','index','enroll','prepare','train','release','tests','audit','verify')][string]$Phase,
    [Parameter(Mandatory)][string]$ExperimentDirectory,[Parameter(Mandatory)][string]$OutputDirectory)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$experiment=[IO.Path]::GetFullPath($ExperimentDirectory)
$output=[IO.Path]::GetFullPath($OutputDirectory)
$allowed=(Join-Path $projectRoot 'artifacts/training-v3')+[IO.Path]::DirectorySeparatorChar
foreach($value in @($experiment,$output)){if(-not $value.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'V3 paths must stay under artifacts/training-v3'}}
if(Test-Path -LiteralPath $output){throw 'V3 supervisor needs a fresh resource directory'}
Import-Module (Join-Path $projectRoot 'scripts/TrainingV2.Memory.psm1') -Force
Import-V2JobInterop
$mutex=[Threading.Mutex]::new($false,(Get-V2SupervisorMutexName));$owned=$false;$job=$null
try{
    try{$owned=$mutex.WaitOne(0)}catch [Threading.AbandonedMutexException]{$owned=$true}
    if(-not $owned){throw 'Another heavy worker owns the 12 GB project budget'}
    $config=Get-Content -LiteralPath (Join-Path $projectRoot 'data/manifests/v2/memory-budget.json') -Raw | ConvertFrom-Json
    New-Item -ItemType Directory -Path $output | Out-Null
    $self=[Diagnostics.Process]::GetCurrentProcess();$self.Refresh()
    if($self.PrivateMemorySize64 -ge 1000000000L){throw 'Supervisor exceeds its 1 GB reserve'}
    $job=[LolAnalytics.TrainingV2.WindowsMemoryJob]::new(11000000000)
    $workerArguments=@('-NoLogo','-NoProfile','-NonInteractive','-File',(Join-Path $PSScriptRoot 'worker_training_v3.ps1'),'-Phase',$Phase,'-ExperimentDirectory',$experiment,'-OutputDirectory',$output)
    $envNames=@($config.thread_environment.PSObject.Properties | ForEach-Object Name)
    $envValues=@($envNames | ForEach-Object {[string]$config.thread_environment.$_})
    $job.Start((Join-Path $PSHOME 'pwsh.exe'),$workerArguments,$projectRoot,[string[]]$envNames,[string[]]$envValues)
    if(-not $job.AssignedBeforeResume -or $job.LimitBytes -gt 11000000000){throw 'Native limit not installed before execution'}
    $maxPrivate=0L;$maxWorking=0L;$maxKernel=0L;$stopAt=$null;$reduced=$false
    $timer=[Diagnostics.Stopwatch]::StartNew()
    $samples=[IO.StreamWriter]::new((Join-Path $output 'resource-samples.jsonl'),$false,[Text.UTF8Encoding]::new($false))
    try{
        do{
            $snapshot=$job.Snapshot();$self.Refresh()
            $private=[long]$snapshot.PrivateBytes+$self.PrivateMemorySize64
            $working=[long]$snapshot.WorkingSetBytes+$self.WorkingSet64
            $maxPrivate=[Math]::Max($maxPrivate,$private);$maxWorking=[Math]::Max($maxWorking,$working)
            $maxKernel=[Math]::Max($maxKernel,[long]$snapshot.KernelPeakJobMemoryBytes)
            $load=[Math]::Max($private,$working)
            $samples.WriteLine(([ordered]@{elapsed_seconds=$timer.Elapsed.TotalSeconds;total_private_bytes=$private;total_working_set_bytes=$working;worker_processes=$snapshot.ProcessIds.Count}|ConvertTo-Json -Compress));$samples.Flush()
            if($load -ge 10000000000L -and -not $reduced){Set-V2Control (Join-Path $output 'control.json') 'reduce_batch' 'soft_limit';$reduced=$true}
            if(($load -ge 11000000000L -or $self.PrivateMemorySize64 -ge 900000000L) -and $null -eq $stopAt){Set-V2Control (Join-Path $output 'control.json') 'checkpoint_and_stop' 'critical_limit';$stopAt=$timer.Elapsed.TotalSeconds}
            if($null -ne $stopAt -and $timer.Elapsed.TotalSeconds-$stopAt -ge 15){$job.Terminate(86);throw 'Worker exceeded stop grace'}
            if($snapshot.ProcessIds.Count -eq 0){break}
            Start-Sleep -Milliseconds 200
        }while($true)
    }finally{$samples.Dispose()}
    $summary=[ordered]@{schema_version=1;phase=$Phase;status=if($snapshot.RootExitCode -eq 0){'completed'}else{'worker_exit_nonzero'};root_exit_code=$snapshot.RootExitCode;duration_seconds=$timer.Elapsed.TotalSeconds;total_budget_bytes=12000000000L;worker_job_limit_bytes=[long]$job.LimitBytes;supervisor_reserve_bytes=1000000000L;native_job_limit_verified=$true;assigned_before_resume=$job.AssignedBeforeResume;active_worker_processes_at_end=$snapshot.ProcessIds.Count;peak_total_private_bytes_sampled=$maxPrivate;peak_total_working_set_bytes_sampled=$maxWorking;kernel_peak_job_memory_bytes=$maxKernel;soft_signal_sent=$reduced;stop_signal_sent=($null -ne $stopAt)}
    $summary|ConvertTo-Json -Depth 5|Set-Content -LiteralPath (Join-Path $output 'run-summary.json') -Encoding utf8
    if($snapshot.RootExitCode -ne 0){throw ('V3 worker failed; inspect '+(Join-Path $output 'python-output.log'))}
    $summary|ConvertTo-Json -Compress
}finally{
    if($job){$job.Dispose()}
    if($owned){$mutex.ReleaseMutex()}
    $mutex.Dispose()
}

if($Phase -eq 'audit'){
    $env:PYTHONPATH=(Join-Path $projectRoot 'src')+[IO.Path]::PathSeparator+$env:PYTHONPATH
    & (Join-Path $projectRoot '.venv/Scripts/python.exe') -B -m lol_analytics.training_v3 --phase seal --output $experiment
    if($LASTEXITCODE -ne 0){throw 'V3 audit resource seal failed'}
}