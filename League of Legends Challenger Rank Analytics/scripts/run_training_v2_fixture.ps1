<# Run only the registered sample through the Windows memory supervisor. #>
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$OutputDirectory,
    [string]$ResumePipelineDirectory=''
)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$outputRoot=[IO.Path]::GetFullPath($OutputDirectory)
Import-Module (Join-Path $PSScriptRoot 'TrainingV2.Memory.psm1') -Force
$workerArguments=@('-NoLogo','-NoProfile','-NonInteractive','-File',(Join-Path $projectRoot 'tests/fixtures/v2_pipeline_worker.ps1'),'-ResultDirectory',(Join-Path $outputRoot 'worker'),'-ControlPath',(Join-Path $outputRoot 'control.json'))
if ($ResumePipelineDirectory) { $workerArguments+=@('-ResumePipelineDirectory',[IO.Path]::GetFullPath($ResumePipelineDirectory)) }
$result=Invoke-V2MemorySupervisor -Executable (Join-Path $PSHOME 'pwsh.exe') -Arguments $workerArguments -OutputDirectory $outputRoot -Purpose 'synthetic_pipeline_test'
$result | ConvertTo-Json -Depth 8
if ($result.status -notin @('completed','stop_request_completed')) { throw ('Fixture did not finish normally: '+$result.status+'; inspect worker/python-output.log') }
