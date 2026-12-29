$ErrorActionPreference='Stop'
$projectRoot=Split-Path $PSScriptRoot -Parent
$python=Join-Path $projectRoot 'runtime\python.exe'
if (-not (Test-Path -LiteralPath $python)) { $python=Join-Path $projectRoot '.venv\Scripts\python.exe' }
if (-not (Test-Path -LiteralPath (Join-Path $projectRoot 'data\remote-settings.json')) -or -not (Test-Path -LiteralPath (Join-Path $projectRoot 'data\ngrok-safeplace.yml'))) {
    Write-Host 'SafePlace is local only. Configure a SECOND ngrok account using SETUP-NGROK.bat when ready. Bank AI was not changed.'
    exit 1
}
$health=$null
try { $health=Invoke-RestMethod -Uri 'http://127.0.0.1:8010/api/health' -TimeoutSec 2 } catch { }
if ($health -and $health.home_version -ne '2.0.0') { throw 'Another service uses port8010. No changes made.' }
if (-not $health) {
    $env:SAFEPLACE_PORT='8010'
    $env:SAFEPLACE_BIND='0.0.0.0'
    $state=Join-Path $projectRoot 'data'
    New-Item -ItemType Directory -Path $state -Force | Out-Null
    $backend=Join-Path $projectRoot 'scripts\run_backend.py'
    Start-Process -FilePath $python -ArgumentList ('"'+$backend+'"') -WorkingDirectory $projectRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $state 'server-output.log') -RedirectStandardError (Join-Path $state 'server-error.log')
    for ($attempt=0; $attempt -lt 30; $attempt++) {
        try { $health=Invoke-RestMethod -Uri 'http://127.0.0.1:8010/api/health' -TimeoutSec 1; break } catch { Start-Sleep -Milliseconds 500 }
    }
    if (-not $health -or $health.home_version -ne '2.0.0') { throw 'Dashboard did not start. Check data/server-error.log.' }
}
# Run in a child PowerShell because the AI launcher intentionally calls exit.
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $projectRoot 'scripts\start_local_ai.ps1')
& $python (Join-Path $projectRoot 'scripts\remote_access.py') start
exit $LASTEXITCODE
