param([switch]$Install)
$ErrorActionPreference='Stop'
$env:PYTHONIOENCODING='utf-8'
$report=[IO.Path]::GetTempFileName()
try {
    $exe=Join-Path $PSScriptRoot 'NRTS.exe'
    $p=Start-Process -FilePath $exe -ArgumentList ('--agent-tools "'+$report+'"') -WindowStyle Hidden -PassThru -Wait
    $tools=Get-Content -LiteralPath $report -Raw -Encoding utf8 | ConvertFrom-Json
    if($p.ExitCode -or $tools.error){throw $tools.error}
    $runtime=(Get-Command $tools.python -CommandType Application -ErrorAction Stop).Source
    if($Install){
        & $runtime -m pip install -r (Join-Path $PSScriptRoot 'requirements.txt')
        if($LASTEXITCODE){exit $LASTEXITCODE}
    }
    $opts=@()
    if($tools.codex){$opts=@('--cli',$tools.codex)}
    & $runtime -B (Join-Path $PSScriptRoot '智能体/doctor.py') @opts
    exit $LASTEXITCODE
} finally {Remove-Item -LiteralPath $report -ErrorAction SilentlyContinue}
