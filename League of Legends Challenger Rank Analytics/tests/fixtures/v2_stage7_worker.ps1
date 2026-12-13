[CmdletBinding()]
param([Parameter(Mandatory)][string]$ResultDirectory,[Parameter(Mandatory)][string]$ControlPath)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
$allowed=(Join-Path $projectRoot 'artifacts/training-v2')+[IO.Path]::DirectorySeparatorChar
$output=[IO.Path]::GetFullPath($ResultDirectory)
foreach($path in @($output,[IO.Path]::GetFullPath($ControlPath))){if(-not $path.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'Audit output/control must stay inside v2 artifacts'}}
New-Item -ItemType Directory -Path $output -Force | Out-Null
$env:PYTHONPATH=(Join-Path $projectRoot 'src')+[IO.Path]::PathSeparator+$env:PYTHONPATH
& (Join-Path $projectRoot '.venv/Scripts/python.exe') (Join-Path $projectRoot 'scripts/audit_training_v2_stage7.py') --output $output --control ([IO.Path]::GetFullPath($ControlPath)) *> (Join-Path $output 'pytest-output.log')
if($LASTEXITCODE -ne 0){throw ('Stage 7 Python audit failed; inspect '+(Join-Path $output 'pytest-output.log'))}
$report=Get-Content -LiteralPath (Join-Path $output 'audit-report.json') -Raw | ConvertFrom-Json
if($report.status -ne 'passed' -or $report.io_audit.violation_count -ne 0){throw 'Audit evidence failed'}
