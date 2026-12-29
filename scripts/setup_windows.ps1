$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $projectRoot
function Run-Checked([string]$program, [string[]]$arguments) {
    & $program @arguments
    if ($LASTEXITCODE -ne 0) { throw "Command failed. Check the error above and rerun setup." }
}
try {
    if (-not (Get-Command python -ErrorAction SilentlyContinue)) { throw 'Install Python 3.12 or later from python.org and enable Add Python to PATH.' }
    if (-not (Test-Path '.venv/Scripts/python.exe')) { Run-Checked 'python' @('-m', 'venv', '.venv') }
    $pythonExe = Join-Path $projectRoot '.venv/Scripts/python.exe'
    Run-Checked $pythonExe @('-m', 'pip', 'install', '-r', 'backend/requirements.txt')
    if (-not (Test-Path 'config/settings.json')) { Copy-Item 'config/settings.example.json' 'config/settings.json' }
    if (Get-Command npm.cmd -ErrorAction SilentlyContinue) {
        Push-Location dashboard
        try {
            Run-Checked 'npm.cmd' @('ci')
            Run-Checked 'npm.cmd' @('run', 'build')
        } finally { Pop-Location }
    } elseif (-not (Test-Path 'dashboard/dist/index.html')) {
        throw 'Install Node.js 22.12 or later, then rerun setup to build the dashboard.'
    } else { Write-Host 'Using the included production dashboard. Install Node.js to rebuild its source.' }
    Run-Checked $pythonExe @('backend/database/initialize.py')
    Write-Host 'Setup complete. Run scripts/start_windows.bat.'
} catch { Write-Error $_; exit 1 }

