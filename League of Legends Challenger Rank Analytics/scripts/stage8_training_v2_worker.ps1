[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$ResultDirectory,
    [Parameter(Mandatory)][string]$ControlPath,
    [Parameter(Mandatory)][string]$EnrollmentManifest
)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$output=[IO.Path]::GetFullPath($ResultDirectory)
$allowed=(Join-Path $projectRoot 'artifacts/training-v2')+[IO.Path]::DirectorySeparatorChar
foreach($path in @($output,[IO.Path]::GetFullPath($ControlPath))){if(-not $path.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'Stage 8 output/control must stay below v2 artifacts'}}
New-Item -ItemType Directory -Path $output -ErrorAction Stop | Out-Null
$env:PYTHONPATH=(Join-Path $projectRoot 'src')+[IO.Path]::PathSeparator+$env:PYTHONPATH
& (Join-Path $projectRoot '.venv/Scripts/python.exe') -u -m lol_analytics.training_v2.stage8 --enrollment ([IO.Path]::GetFullPath($EnrollmentManifest)) --output $output --control ([IO.Path]::GetFullPath($ControlPath)) *> (Join-Path $output 'python-output.log')
if($LASTEXITCODE -ne 0){throw ('Stage 8 worker failed; inspect '+(Join-Path $output 'python-output.log'))}
$report=Get-Content -LiteralPath (Join-Path $output 'stage8-profile.json') -Raw | ConvertFrom-Json
if($report.status -ne 'completed' -or -not $report.profiling_performed -or $report.actual_real_matches_processed -ne 450){throw 'Stage 8 worker evidence is incomplete'}
