$ErrorActionPreference='Stop'
$projectRoot=Split-Path $PSScriptRoot -Parent
$pythonExe=Join-Path $projectRoot '.venv/Scripts/python.exe'
if (-not (Test-Path $pythonExe)) { $pythonExe=Join-Path $projectRoot 'runtime/python.exe' }
if (-not (Test-Path $pythonExe)) { $pythonExe='python' }
& $pythonExe (Join-Path $PSScriptRoot 'package.py')
if ($LASTEXITCODE -ne 0) { throw 'Packaging failed' }

