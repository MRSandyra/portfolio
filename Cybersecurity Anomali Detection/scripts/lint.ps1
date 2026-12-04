[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$php = Get-Command php -ErrorAction SilentlyContinue
if ($null -eq $php) {
    Write-Error 'PHP CLI was not found on PATH.'
}

$projectRoot = Split-Path -Parent $PSScriptRoot
$targets = @('public', 'src', 'config', 'tests') | ForEach-Object {
    Join-Path $projectRoot $_
}
$files = Get-ChildItem -LiteralPath $targets -Filter '*.php' -File -Recurse | Sort-Object FullName

$failed = $false
foreach ($file in $files) {
    & $php.Source -l $file.FullName
    if ($LASTEXITCODE -ne 0) {
        $failed = $true
    }
}

if ($failed) {
    exit 1
}

Write-Host "PHP lint passed for $($files.Count) files."
