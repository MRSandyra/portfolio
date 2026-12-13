[CmdletBinding()]
param()
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$testRoot=Join-Path $projectRoot ('artifacts/training-v3/native-tests-'+[guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $testRoot | Out-Null
Import-Module (Join-Path $projectRoot 'scripts/TrainingV2.Memory.psm1') -Force
$bindings=@('scripts/run_training_v3.ps1','scripts/worker_training_v3.ps1','scripts/windows/V2MemoryJob.cs','tests/test_training_v3_native.ps1' | ForEach-Object {[ordered]@{path=$_;sha256=(Get-FileHash -LiteralPath (Join-Path $projectRoot $_) -Algorithm SHA256).Hash.ToLowerInvariant()}})
$checks=[Collections.Generic.List[object]]::new()
function Reject-V3([string]$Name,[hashtable]$Parameters,[string]$Pattern,[string]$AbsentPath){
    $rejected=$false
    try{& (Join-Path $projectRoot 'scripts/run_training_v3.ps1') @Parameters | Out-Null}
    catch{if($_.Exception.Message -like $Pattern){$rejected=$true}else{throw}}
    if(-not $rejected -or ($AbsentPath -and (Test-Path -LiteralPath $AbsentPath))){throw ('V3 native guard failed: '+$Name)}
    $checks.Add([ordered]@{name=$Name;passed=$true})
}
$bad=Join-Path $testRoot 'invalid-phase'
Reject-V3 'invalid_phase' @{Phase='not-a-phase';ExperimentDirectory=$testRoot;OutputDirectory=$bad} '*validate argument*Phase*' $bad
$outside=Join-Path $projectRoot ('data/raw/v3-forbidden-'+[guid]::NewGuid().ToString('N'))
Reject-V3 'outside_output' @{Phase='bootstrap';ExperimentDirectory=$testRoot;OutputDirectory=$outside} '*V3 paths*' $outside
Reject-V3 'existing_output' @{Phase='bootstrap';ExperimentDirectory=$testRoot;OutputDirectory=$testRoot} '*fresh resource directory*' ''
if(-not ('V2NamedMutexHolder' -as [type])){Add-Type -Path (Join-Path $projectRoot 'tests/fixtures/V2NamedMutexHolder.cs')}
$holder=[V2NamedMutexHolder]::new((Get-V2SupervisorMutexName))
$blocked=Join-Path $testRoot 'concurrent'
try{Reject-V3 'shared_project_budget' @{Phase='bootstrap';ExperimentDirectory=$testRoot;OutputDirectory=$blocked} '*owns the 12 GB project budget*' $blocked}
finally{$holder.Dispose()}
foreach($b in $bindings){if((Get-FileHash -LiteralPath (Join-Path $projectRoot $b.path) -Algorithm SHA256).Hash.ToLowerInvariant() -ne $b.sha256){throw 'Guard code changed during tests'}}
$result=[ordered]@{status='passed';checks_passed=$checks.Count;checks=$checks.ToArray();code_bindings=$bindings}
$result|ConvertTo-Json -Depth 6|Set-Content -LiteralPath (Join-Path $testRoot 'native-tests.json') -Encoding utf8
[ordered]@{status='passed';checks_passed=$checks.Count;output=(Join-Path $testRoot 'native-tests.json')}|ConvertTo-Json
