[CmdletBinding()]
param(
    [ValidateSet('Demo','Tests','ReviewExport','ReviewCheck','Notebook','Verify','FinalAudit')][string]$Mode='Demo',
    [string]$OutputDirectory='',
    [string]$PythonExecutable='',
    [switch]$VerifyLocalArtifacts
)
$ErrorActionPreference='Stop'
if(-not $IsWindows -or $PSVersionTable.PSVersion.Major -lt 7){throw 'Use PowerShell 7 on Windows; Linux: uv run --locked python scripts/portfolio_demo.py'}
if($VerifyLocalArtifacts -and $Mode -ne 'Verify'){throw 'VerifyLocalArtifacts requires Verify mode'}
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
if(-not $OutputDirectory){$OutputDirectory=Join-Path $projectRoot ('artifacts/portfolio-demo/'+[guid]::NewGuid().ToString('N'))}
$output=[IO.Path]::GetFullPath($OutputDirectory)
$allowed=(Join-Path $projectRoot 'artifacts/portfolio-demo')+[IO.Path]::DirectorySeparatorChar
if(-not $output.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'Output must stay under artifacts/portfolio-demo'}
if(Test-Path -LiteralPath $output){throw 'Use a fresh output directory; existing results are preserved'}
if($PythonExecutable -and -not (Test-Path -LiteralPath $PythonExecutable -PathType Leaf)){throw 'Python executable does not exist'}
if(-not $PythonExecutable -and -not (Test-Path -LiteralPath (Join-Path $projectRoot '.venv/Scripts/python.exe')) -and -not (Get-Command uv -ErrorAction SilentlyContinue)){throw 'Install uv first: https://docs.astral.sh/uv/getting-started/installation/'}
Import-Module (Join-Path $projectRoot 'scripts/TrainingV2.Memory.psm1') -Force
Import-V2JobInterop
$mutex=[Threading.Mutex]::new($false,(Get-V2SupervisorMutexName));$owned=$false;$job=$null
try{
    try{$owned=$mutex.WaitOne(0)}catch [Threading.AbandonedMutexException]{$owned=$true}
    if(-not $owned){throw 'Another heavy worker owns the project 12 GB budget'}
    New-Item -ItemType Directory -Path $output -Force | Out-Null
    $self=[Diagnostics.Process]::GetCurrentProcess();$self.Refresh()
    if($self.PrivateMemorySize64 -ge 900000000L){throw 'Supervisor reserve exceeded'}
    $job=[LolAnalytics.TrainingV2.WindowsMemoryJob]::new(11000000000)
    $arguments=@('-NoLogo','-NoProfile','-NonInteractive','-File',(Join-Path $PSScriptRoot 'portfolio_worker.ps1'),'-Mode',$Mode,'-OutputDirectory',$output)
    if($PythonExecutable){$arguments+=@('-PythonExecutable',[IO.Path]::GetFullPath($PythonExecutable))}
    if($VerifyLocalArtifacts){$arguments+='-VerifyLocalArtifacts'}
    $config=Get-Content -LiteralPath (Join-Path $projectRoot 'data/manifests/v2/memory-budget.json') -Raw | ConvertFrom-Json
    $jobNonce=[guid]::NewGuid().ToString('N');$jobEvidence=Join-Path $output 'native-job.json'
    $names=@($config.thread_environment.PSObject.Properties | ForEach-Object Name)+@('PYTHONDONTWRITEBYTECODE','PYTHONPATH','LOL_PORTFOLIO_JOB_EVIDENCE','LOL_PORTFOLIO_JOB_NONCE')
    $values=@($config.thread_environment.PSObject.Properties | ForEach-Object {[string]$_.Value})+@('1',(Join-Path $projectRoot 'src'),$jobEvidence,$jobNonce)
    $job.Start((Join-Path $PSHOME 'pwsh.exe'),[string[]]$arguments,$projectRoot,[string[]]$names,[string[]]$values)
    if(-not $job.AssignedBeforeResume -or $job.LimitBytes -gt 11000000000){throw 'Memory limit missing before worker start'}
    $jobRecord=[ordered]@{nonce=$jobNonce;assigned_before_resume=$job.AssignedBeforeResume;worker_job_limit_bytes=[long]$job.LimitBytes;root_worker_pid=$job.RootProcessId}
    $temporary=$jobEvidence+'.tmp'
    $jobRecord|ConvertTo-Json|Set-Content -LiteralPath $temporary -Encoding utf8
    [IO.File]::Move($temporary,$jobEvidence)
    $timer=[Diagnostics.Stopwatch]::StartNew();$maxPrivate=0L;$maxWorking=0L;$maxKernel=0L
    $writer=[IO.StreamWriter]::new((Join-Path $output 'resource-samples.jsonl'),$false,[Text.UTF8Encoding]::new($false))
    try{
        do{
            $snapshot=$job.Snapshot();$self.Refresh()
            $private=[long]$snapshot.PrivateBytes+$self.PrivateMemorySize64
            $working=[long]$snapshot.WorkingSetBytes+$self.WorkingSet64
            $maxPrivate=[Math]::Max($maxPrivate,$private);$maxWorking=[Math]::Max($maxWorking,$working)
            $maxKernel=[Math]::Max($maxKernel,[long]$snapshot.KernelPeakJobMemoryBytes)
            $writer.WriteLine(([ordered]@{elapsed_seconds=$timer.Elapsed.TotalSeconds;total_private_bytes=$private;total_working_set_bytes=$working;worker_processes=$snapshot.ProcessIds.Count}|ConvertTo-Json -Compress));$writer.Flush()
            if([Math]::Max($private,$working) -ge 11000000000L -or $self.PrivateMemorySize64 -ge 900000000L -or $timer.Elapsed.TotalSeconds -ge 600){$job.Terminate(86);throw 'Portfolio worker stopped by resource guard'}
            if($snapshot.ProcessIds.Count -eq 0){break}
            Start-Sleep -Milliseconds 200
        }while($true)
    }finally{$writer.Dispose()}
    $summary=[ordered]@{schema_version=1;purpose='portfolio_'+$Mode.ToLowerInvariant();status=if($snapshot.RootExitCode -eq 0){'completed'}else{'worker_exit_nonzero'};root_exit_code=$snapshot.RootExitCode;duration_seconds=$timer.Elapsed.TotalSeconds;total_budget_bytes=12000000000L;worker_job_limit_bytes=[long]$job.LimitBytes;supervisor_reserve_bytes=1000000000L;native_job_limit_verified=$true;assigned_before_resume=$job.AssignedBeforeResume;active_worker_processes_at_end=$snapshot.ProcessIds.Count;peak_total_private_bytes_sampled=$maxPrivate;peak_total_working_set_bytes_sampled=$maxWorking;kernel_peak_job_memory_bytes=$maxKernel}
    $summary | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $output 'run-summary.json') -Encoding utf8
    if($snapshot.RootExitCode -ne 0){Get-Content -LiteralPath (Join-Path $output 'worker.log') -Tail 30;throw 'Portfolio worker failed; inspect worker.log'}
    $summary | ConvertTo-Json -Compress
    if($Mode -eq 'Demo'){Write-Output ('Open: '+(Join-Path $output 'demo/site/index.html'))}
    else{Write-Output ('Evidence: '+$output)}
}finally{
    if($job){$job.Dispose()}
    if($owned){$mutex.ReleaseMutex()}
    $mutex.Dispose()
}
