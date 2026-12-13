<# Fixed, synthetic-only pipeline worker. Python and all descendants inherit the Job Object. #>
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$ResultDirectory,
    [Parameter(Mandatory)][string]$ControlPath,
    [string]$ResumePipelineDirectory=''
)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
$allowed=[IO.Path]::GetFullPath((Join-Path $projectRoot 'artifacts/training-v2'))+[IO.Path]::DirectorySeparatorChar
$resultRoot=[IO.Path]::GetFullPath($ResultDirectory)
foreach ($path in @($resultRoot,[IO.Path]::GetFullPath($ControlPath))) {
    if (-not $path.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)) { throw 'Fixture outputs must stay inside artifacts/training-v2' }
}
$pipelineRoot=Join-Path $resultRoot 'pipeline'
if ($ResumePipelineDirectory) {
    $pipelineRoot=[IO.Path]::GetFullPath($ResumePipelineDirectory)
    if (-not $pipelineRoot.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)) { throw 'Resume directory is outside v2 outputs' }
}
New-Item -ItemType Directory -Path $resultRoot -Force | Out-Null
$python=Join-Path $projectRoot '.venv/Scripts/python.exe'
$arguments=@('-m','lol_analytics.training_v2','--output',$pipelineRoot,'--control',[IO.Path]::GetFullPath($ControlPath))
if ($ResumePipelineDirectory) { $arguments+='--resume' }
$env:PYTHONPATH=(Join-Path $projectRoot 'src')+[IO.Path]::PathSeparator+$env:PYTHONPATH
$logPath=Join-Path $resultRoot 'python-output.log'
& $python @arguments *> $logPath
if ($LASTEXITCODE -ne 0) { throw ('Python pipeline failed; inspect '+$logPath) }
$quality=Get-Content -LiteralPath (Join-Path $pipelineRoot 'quality-report.json') -Raw | ConvertFrom-Json
if (-not $quality.synthetic_only -or $quality.real_training_performed) { throw 'Fixture evidence must remain synthetic and contain no training' }
[ordered]@{
    status=$quality.status;phase=$quality.phase;pipeline_directory=$pipelineRoot;counts=$quality.counts
    synthetic_only=$true;real_training_performed=$false;pipeline_resume_implemented=$true
} | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $resultRoot 'worker-summary.json') -Encoding utf8
