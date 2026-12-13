[CmdletBinding()]
param([Parameter(Mandatory)][string]$Phase,[Parameter(Mandatory)][string]$ExperimentDirectory,[Parameter(Mandatory)][string]$OutputDirectory)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$env:PYTHONPATH=(Join-Path $projectRoot 'src')+[IO.Path]::PathSeparator+$env:PYTHONPATH
& (Join-Path $projectRoot '.venv/Scripts/python.exe') -B -u -m lol_analytics.training_v3 --phase $Phase --output ([IO.Path]::GetFullPath($ExperimentDirectory)) --control (Join-Path ([IO.Path]::GetFullPath($OutputDirectory)) 'control.json') *> (Join-Path ([IO.Path]::GetFullPath($OutputDirectory)) 'python-output.log')
if($LASTEXITCODE -ne 0){throw 'V3 Python worker failed'}
