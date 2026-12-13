[CmdletBinding()]
param([Parameter(Mandatory)][string]$ResultDirectory,[Parameter(Mandatory)][string]$ControlPath,
    [Parameter(Mandatory)][string]$PredecessorManifest,[Parameter(Mandatory)][string]$AuditDirectory)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$output=[IO.Path]::GetFullPath($ResultDirectory)
$allowed=(Join-Path $projectRoot 'artifacts/training-v2')+[IO.Path]::DirectorySeparatorChar
foreach($path in @($output,[IO.Path]::GetFullPath($ControlPath),[IO.Path]::GetFullPath($AuditDirectory))){if(-not $path.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'Stage 11 paths must stay inside v2 artifacts'}}
New-Item -ItemType Directory -Path $output -ErrorAction Stop | Out-Null
$env:PYTHONPATH=(Join-Path $projectRoot 'src')+[IO.Path]::PathSeparator+$env:PYTHONPATH
& (Join-Path $projectRoot '.venv/Scripts/python.exe') -u -m lol_analytics.training_v2.stage11 --predecessor ([IO.Path]::GetFullPath($PredecessorManifest)) --output $output --control ([IO.Path]::GetFullPath($ControlPath)) --audit ([IO.Path]::GetFullPath($AuditDirectory)) *> (Join-Path $output 'python-output.log')
if($LASTEXITCODE -ne 0){throw ('Stage 11 failed; inspect '+(Join-Path $output 'python-output.log'))}
$report=Get-Content -LiteralPath (Join-Path $output 'stage11-evaluation.json') -Raw | ConvertFrom-Json
if($report.status -ne 'evaluation_completed_pending_supervisor_seal' -or $report.model_fit_count -ne 0){throw 'Stage 11 evidence is incomplete'}
