[CmdletBinding()]
param([Parameter(Mandatory)][string]$OutputDirectory,[Parameter(Mandatory)][string]$RunDirectory,
    [Parameter(Mandatory)][string]$AuditDirectory,[Parameter(Mandatory)][string]$ProtocolEvidence,
    [Parameter(Mandatory)][string]$MemoryEvidence)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$output=[IO.Path]::GetFullPath($OutputDirectory)
Import-Module (Join-Path $PSScriptRoot 'TrainingV2.Memory.psm1') -Force
$workerArguments=@('-NoLogo','-NoProfile','-NonInteractive','-File',(Join-Path $projectRoot 'scripts/finalize_training_v2_worker.ps1'),'-ResultDirectory',(Join-Path $output 'worker'),'-ControlPath',(Join-Path $output 'control.json'),'-RunDirectory',[IO.Path]::GetFullPath($RunDirectory),'-AuditDirectory',[IO.Path]::GetFullPath($AuditDirectory),'-ProtocolEvidence',[IO.Path]::GetFullPath($ProtocolEvidence),'-MemoryEvidence',[IO.Path]::GetFullPath($MemoryEvidence))
$result=Invoke-V2MemorySupervisor -Executable (Join-Path $PSHOME 'pwsh.exe') -Arguments $workerArguments -OutputDirectory $output -Purpose 'frozen_artifact_report'
$result | ConvertTo-Json -Depth 8
if($result.status -ne 'completed' -or $result.root_exit_code -ne 0 -or -not $result.native_job_limit_verified -or $result.active_worker_processes_at_end -ne 0){throw 'Stage 12 freeze did not complete under native supervisor'}
$env:PYTHONPATH=(Join-Path $projectRoot 'src')+[IO.Path]::PathSeparator+$env:PYTHONPATH
# Small closure after the native worker exits: bind its completed resource summary.
& (Join-Path $projectRoot '.venv/Scripts/python.exe') -B (Join-Path $PSScriptRoot 'finalize_training_v2_stages11_12.py') --seal-supervisor $output
if($LASTEXITCODE -ne 0){throw 'Stage 12 completion was not sealed'}
