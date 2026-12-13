[CmdletBinding()]
param([Parameter(Mandatory)][ValidateSet('Demo','Tests','ReviewExport','ReviewCheck','Notebook','Verify','FinalAudit')][string]$Mode,
      [Parameter(Mandatory)][string]$OutputDirectory,[string]$PythonExecutable='', [switch]$VerifyLocalArtifacts)
$ErrorActionPreference='Stop'
$root=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$output=[IO.Path]::GetFullPath($OutputDirectory)
$env:PYTHONPATH=Join-Path $root 'src'
$env:PYTHONDONTWRITEBYTECODE='1'
if($Mode -eq 'Notebook'){
    $env:IPYTHONDIR=Join-Path $output 'ipython'
    $env:JUPYTER_CONFIG_DIR=Join-Path $output 'jupyter-config'
    $env:JUPYTER_RUNTIME_DIR=Join-Path $output 'jupyter-runtime'
}
$arguments=switch($Mode){
    'Demo' {@('-B','-m','lol_analytics.portfolio_demo','--output',(Join-Path $output 'demo'))}
    'ReviewExport' {@('-B','-m','lol_analytics.portfolio_demo','--export-review')}
    'ReviewCheck' {@('-B','-m','lol_analytics.portfolio_demo','--check-review')}
    'FinalAudit' {@('-B','-m','lol_analytics.cli','audit-final-results')}
    'Tests' {
        $testRoot=Join-Path $root ('artifacts/training-v3/portfolio-tests-'+[guid]::NewGuid().ToString('N'))
        New-Item -ItemType Directory -Path $testRoot | Out-Null
        [ordered]@{test_directory=$testRoot}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $output 'test-location.json') -Encoding utf8
        @('-B','-m','lol_analytics.training_v3','--phase','tests','--output',$testRoot)
    }
    'Notebook' {@('-B','-m','jupyter','nbconvert','--to','notebook','--execute',(Join-Path $root 'notebooks/case_study.ipynb'),'--output-dir',(Join-Path $output 'notebook'),'--ExecutePreprocessor.timeout=180')}
    'Verify' {
        $command=@('-B',(Join-Path $root 'scripts/verify_portfolio.py'))
        if($VerifyLocalArtifacts){$command+='--local-artifacts'}
        $command
    }
}
if($PythonExecutable){
    & $PythonExecutable @arguments *> (Join-Path $output 'worker.log')
}elseif(Get-Command uv -ErrorAction SilentlyContinue){
    $extra=if($Mode -in @('Tests','Notebook')){@('--extra','dev')}else{@()}
    & uv run --locked @extra python @arguments *> (Join-Path $output 'worker.log')
}else{
    & (Join-Path $root '.venv/Scripts/python.exe') @arguments *> (Join-Path $output 'worker.log')
}
if($LASTEXITCODE -ne 0){throw 'Portfolio command failed'}
