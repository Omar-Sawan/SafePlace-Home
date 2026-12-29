$ErrorActionPreference='Stop'
$projectRoot=Split-Path $PSScriptRoot -Parent
$pidFile=Join-Path $projectRoot 'data/server.pid'
if (-not (Test-Path $pidFile)) { Write-Host 'No recorded SafePlace server. Use Ctrl+C in a manually started server terminal.'; exit }
$serverPid=[int](Get-Content -Raw $pidFile)
$process=Get-CimInstance Win32_Process -Filter "ProcessId = $serverPid"
$scriptPath=Join-Path $PSScriptRoot 'run_backend.py'
if ($process -and $process.CommandLine -and $process.CommandLine.IndexOf($scriptPath, [StringComparison]::OrdinalIgnoreCase) -ge 0) {
    Stop-Process -Id $serverPid
    Remove-Item -LiteralPath $pidFile
    Write-Host 'SafePlace server stopped.'
} else {
    Write-Host 'PID no longer matches this SafePlace launcher. No process was stopped.'
}

