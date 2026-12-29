$ErrorActionPreference='Stop'
$projectRoot=Split-Path $PSScriptRoot -Parent
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'install_ngrok.ps1')
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$python=Join-Path $projectRoot 'runtime\python.exe'
if (-not (Test-Path -LiteralPath $python)) { $python=Join-Path $projectRoot '.venv\Scripts\python.exe' }
& $python (Join-Path $PSScriptRoot 'remote_access.py') setup
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'start_remote.ps1')
exit $LASTEXITCODE
