[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$php = Get-Command php -ErrorAction SilentlyContinue
if ($null -eq $php) {
    Write-Error 'PHP CLI was not found on PATH.'
}

$extensions = & $php.Source -m
if ($extensions -notcontains 'fileinfo') {
    $iniOutput = & $php.Source --ini
    Write-Host $iniOutput
    Write-Error 'Required extension "fileinfo" is disabled. Open the loaded php.ini, uncomment extension=fileinfo, then restart PowerShell.'
}

& (Join-Path $PSScriptRoot 'lint.ps1')
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

& $php.Source (Join-Path $projectRoot 'tests\run.php')
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$python = Get-Command python -ErrorAction SilentlyContinue
if ($null -eq $python) {
    Write-Error 'Python CLI was not found on PATH.'
}
Push-Location $projectRoot
try {
    & $python.Source -m unittest tests/test_analyzer_concurrency.py
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    Pop-Location
}

Write-Host 'All available security tests passed.'
