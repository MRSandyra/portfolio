[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$OutputDirectory,
    [Parameter(Mandatory)][string]$EnrollmentManifest,
    [string]$PredecessorManifest='data/manifests/v2/stages-1-8-audit.json'
)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$output=[IO.Path]::GetFullPath($OutputDirectory)
Import-Module (Join-Path $PSScriptRoot 'TrainingV2.Memory.psm1') -Force
$workerArguments=@('-NoLogo','-NoProfile','-NonInteractive','-File',(Join-Path $projectRoot 'scripts/stage9_training_v2_worker.ps1'),'-ResultDirectory',(Join-Path $output 'worker'),'-ControlPath',(Join-Path $output 'control.json'),'-EnrollmentManifest',[IO.Path]::GetFullPath($EnrollmentManifest),'-PredecessorManifest',[IO.Path]::GetFullPath($PredecessorManifest))
$result=Invoke-V2MemorySupervisor -Executable (Join-Path $PSHOME 'pwsh.exe') -Arguments $workerArguments -OutputDirectory $output -Purpose 'real_pipeline' -CohortKey 'historical_asia_unseen_v2' -EnrollmentManifest $EnrollmentManifest
$result | ConvertTo-Json -Depth 8
if($result.status -ne 'completed' -or $result.root_exit_code -ne 0 -or -not $result.native_job_limit_verified -or $result.active_worker_processes_at_end -ne 0){throw 'Stage 9 did not finish under the verified memory supervisor'}

