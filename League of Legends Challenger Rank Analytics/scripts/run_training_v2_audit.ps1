[CmdletBinding()]
param([Parameter(Mandatory)][string]$OutputDirectory)
$ErrorActionPreference='Stop'
$root=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$output=[IO.Path]::GetFullPath($OutputDirectory)
Import-Module (Join-Path $PSScriptRoot 'TrainingV2.Memory.psm1') -Force
$workerArguments=@('-NoLogo','-NoProfile','-NonInteractive','-File',(Join-Path $root 'tests/fixtures/v2_stage7_worker.ps1'),'-ResultDirectory',(Join-Path $output 'worker'),'-ControlPath',(Join-Path $output 'control.json'))
$result=Invoke-V2MemorySupervisor -Executable (Join-Path $PSHOME 'pwsh.exe') -Arguments $workerArguments -OutputDirectory $output -Purpose 'synthetic_stage7_audit'
$result|ConvertTo-Json -Depth 8
if($result.status -ne 'completed' -or $result.root_exit_code -ne 0){throw ('Stage 7 audit did not complete normally: '+$result.status)}
