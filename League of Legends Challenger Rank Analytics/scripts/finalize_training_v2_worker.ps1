[CmdletBinding()]
param([Parameter(Mandatory)][string]$ResultDirectory,[Parameter(Mandatory)][string]$ControlPath,
    [Parameter(Mandatory)][string]$RunDirectory,[Parameter(Mandatory)][string]$AuditDirectory,
    [Parameter(Mandatory)][string]$ProtocolEvidence,[Parameter(Mandatory)][string]$MemoryEvidence)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$output=[IO.Path]::GetFullPath($ResultDirectory)
$allowed=(Join-Path $projectRoot 'artifacts/training-v2')+[IO.Path]::DirectorySeparatorChar
foreach($value in @($output,$ControlPath,$RunDirectory,$AuditDirectory,$ProtocolEvidence,$MemoryEvidence)){
    if(-not [IO.Path]::GetFullPath($value).StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)){throw 'Finalization only accepts v2 artifact paths'}
}
New-Item -ItemType Directory -Path $output -ErrorAction Stop | Out-Null
$env:PYTHONPATH=(Join-Path $projectRoot 'src')+[IO.Path]::PathSeparator+$env:PYTHONPATH
& (Join-Path $projectRoot '.venv/Scripts/python.exe') -B (Join-Path $PSScriptRoot 'finalize_training_v2_stages11_12.py') --output $output --run ([IO.Path]::GetFullPath($RunDirectory)) --audit ([IO.Path]::GetFullPath($AuditDirectory)) --protocol-tests ([IO.Path]::GetFullPath($ProtocolEvidence)) --memory-tests ([IO.Path]::GetFullPath($MemoryEvidence)) *> (Join-Path $output 'python-output.log')
if($LASTEXITCODE -ne 0){throw ('Finalization failed; inspect '+(Join-Path $output 'python-output.log'))}
