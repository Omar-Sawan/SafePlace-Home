$ErrorActionPreference='Stop'
Push-Location (Join-Path (Split-Path $PSScriptRoot -Parent) 'dashboard')
try {
    npm.cmd ci
    if ($LASTEXITCODE -ne 0) { throw 'npm ci failed' }
    npm.cmd run build
    if ($LASTEXITCODE -ne 0) { throw 'Dashboard build failed' }
} finally { Pop-Location }

