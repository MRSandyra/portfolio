<# Windows resource supervisor entry point. Does not grant data/cohort access. #>
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Executable,
    [Parameter(Mandatory)][string[]]$WorkerArguments,
    [Parameter(Mandatory)][string]$OutputDirectory,
    [ValidateSet('synthetic_resource_test','synthetic_pipeline_test','synthetic_stage7_audit','real_pipeline')][string]$Purpose='real_pipeline',
    [string]$CohortKey='',
    [string]$EnrollmentManifest=''
)
$ErrorActionPreference='Stop'
Import-Module (Join-Path $PSScriptRoot 'TrainingV2.Memory.psm1') -Force
$result=Invoke-V2MemorySupervisor -Executable $Executable -Arguments $WorkerArguments -OutputDirectory $OutputDirectory -Purpose $Purpose -CohortKey $CohortKey -EnrollmentManifest $EnrollmentManifest
$result | ConvertTo-Json -Depth 8
if ($result.status -in @('setup_failed','supervision_failed')) { throw ('Resource supervisor failed closed: '+$result.failure) }
