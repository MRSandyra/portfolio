<# Rebuild the project environment with a directly supplied system Python.
Preserves the old environment; restores it on failure. No recursive deletion.
Uses uv.lock, without interpreter downloads. Offline is the default.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$PythonExecutable,
    [string]$UvExecutable='uv',
    [switch]$AllowNetwork
)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$venv=[IO.Path]::GetFullPath((Join-Path $projectRoot '.venv'))
$suffix=[DateTimeOffset]::UtcNow.ToString('yyyyMMddTHHmmssZ')+'-'+[guid]::NewGuid().ToString('N').Substring(0,8)
$backup=[IO.Path]::GetFullPath((Join-Path $projectRoot ('.venv-backup-'+$suffix)))
$failed=[IO.Path]::GetFullPath((Join-Path $projectRoot ('.venv-failed-'+$suffix)))
foreach ($target in @($venv,$backup,$failed)) {
    if (-not $target.StartsWith($projectRoot+[IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase) -or (Split-Path -Parent $target) -ine $projectRoot) { throw 'Environment paths must be direct children of this project' }
}
$pythonItem=Get-Item -LiteralPath $PythonExecutable
if ($pythonItem.PSIsContainer) { $pythonItem=Get-Item -LiteralPath (Join-Path $pythonItem.FullName 'python.exe') }
$python=$pythonItem.FullName
if ($python.StartsWith($venv+[IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)) { throw 'Supply a system Python outside the existing venv' }
$probeOutput=& $python -c 'import json,struct,sys; print(json.dumps({"version":list(sys.version_info[:3]),"executable":sys.executable,"base_prefix":sys.base_prefix,"bits":struct.calcsize("P")*8}))'
if ($LASTEXITCODE -ne 0) { throw 'System Python preflight failed; existing venv has not been changed' }
$probe=($probeOutput -join [Environment]::NewLine) | ConvertFrom-Json
if ($probe.version[0] -ne 3 -or $probe.version[1] -notin @(11,12) -or $probe.bits -ne 64) { throw 'uv.lock/project require system CPython 3.11 or 3.12, x64' }
$python=[string]$probe.executable
$uv=(Get-Command $UvExecutable -CommandType Application -ErrorAction Stop).Source
if (Test-Path -LiteralPath $venv) {
    if ((Get-Item -LiteralPath $venv).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Refusing to rename a linked venv directory' }
}
$lockPath=Join-Path $projectRoot 'uv.lock'
$lockHash=(Get-FileHash -LiteralPath $lockPath -Algorithm SHA256).Hash
$oldEnvironment=[Environment]::GetEnvironmentVariable('UV_PROJECT_ENVIRONMENT','Process')
$oldDownloads=[Environment]::GetEnvironmentVariable('UV_PYTHON_DOWNLOADS','Process')
$oldMoved=$false
$creationStarted=$false
Push-Location -LiteralPath $projectRoot
try {
    if (Test-Path -LiteralPath $venv) {
        Rename-Item -LiteralPath $venv -NewName (Split-Path -Leaf $backup)
        $oldMoved=$true
    }
    $creationStarted=$true
    & $python -m venv $venv
    if ($LASTEXITCODE -ne 0) { throw 'System Python could not create the new environment' }
    $env:UV_PROJECT_ENVIRONMENT=$venv
    $env:UV_PYTHON_DOWNLOADS='never'
    $syncArguments=@('sync','--locked','--all-extras','--python',$python,'--no-python-downloads')
    if (-not $AllowNetwork) { $syncArguments+='--offline' }
    & $uv @syncArguments
    if ($LASTEXITCODE -ne 0) { throw 'Locked dependency sync failed (offline cache may be incomplete)' }
    $newPython=Join-Path $venv 'Scripts/python.exe'
    $newProbeOutput=& $newPython -c 'import json,sys,numpy,pandas,pyarrow,sklearn,pytest; print(json.dumps({"executable":sys.executable,"base_prefix":sys.base_prefix,"version":list(sys.version_info[:3])}))'
    if ($LASTEXITCODE -ne 0) { throw 'The rebuilt interpreter/dependency preflight failed' }
    $newProbe=($newProbeOutput -join [Environment]::NewLine) | ConvertFrom-Json
    if ([IO.Path]::GetFullPath($newProbe.base_prefix) -ine [IO.Path]::GetFullPath($probe.base_prefix)) { throw 'Rebuilt venv does not use the supplied system Python base' }
    if ((Get-FileHash -LiteralPath $lockPath -Algorithm SHA256).Hash -cne $lockHash) { throw 'Dependency lock changed unexpectedly' }
    [ordered]@{status='ready';python=$newPython;system_python=$probe;backup_directory=if($oldMoved){$backup}else{$null};lock_unchanged=$true} | ConvertTo-Json -Depth 5
} catch {
    $originalFailure=$_
    if ($creationStarted -and (Test-Path -LiteralPath $venv)) { Rename-Item -LiteralPath $venv -NewName (Split-Path -Leaf $failed) }
    if ($oldMoved) { Rename-Item -LiteralPath $backup -NewName '.venv' }
    throw $originalFailure
} finally {
    [Environment]::SetEnvironmentVariable('UV_PROJECT_ENVIRONMENT',$oldEnvironment,'Process')
    [Environment]::SetEnvironmentVariable('UV_PYTHON_DOWNLOADS',$oldDownloads,'Process')
    Pop-Location
}
