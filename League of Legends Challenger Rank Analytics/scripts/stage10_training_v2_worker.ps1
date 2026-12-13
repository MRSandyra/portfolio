[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$ResultDirectory,
    [Parameter(Mandatory)][string]$ControlPath,
    [Parameter(Mandatory)][string]$PredecessorManifest
)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$output=[IO.Path]::GetFullPath($ResultDirectory)
$allowed=(Join-Path $projectRoot 'artifacts/training-v2')+[IO.Path]::DirectorySeparatorChar
foreach($path in @($output,[IO.Path]::GetFullPath($ControlPath))){if(-not $path.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'Stage 10 outputs must stay inside v2 artifacts'}}
New-Item -ItemType Directory -Path $output -ErrorAction Stop | Out-Null
$env:PYTHONPATH=(Join-Path $projectRoot 'src')+[IO.Path]::PathSeparator+$env:PYTHONPATH
& (Join-Path $projectRoot '.venv/Scripts/python.exe') -u -m lol_analytics.training_v2.stage10 --predecessor ([IO.Path]::GetFullPath($PredecessorManifest)) --output $output --control ([IO.Path]::GetFullPath($ControlPath)) *> (Join-Path $output 'python-output.log')
if($LASTEXITCODE -ne 0){throw ('Stage 10 worker failed; inspect '+(Join-Path $output 'python-output.log'))}
$report=Get-Content -LiteralPath (Join-Path $output 'stage10-refit.json') -Raw | ConvertFrom-Json
if($report.status -ne 'completed' -or -not $report.final_refit_performed -or $report.model_fit_count -ne 2){throw 'Stage 10 evidence is incomplete'}

