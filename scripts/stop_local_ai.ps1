$projectRoot = Split-Path $PSScriptRoot -Parent
$metadata = Join-Path $projectRoot 'data\local-ai-process.json'
if (-not (Test-Path -LiteralPath $metadata)) { exit }
$saved = Get-Content -LiteralPath $metadata -Raw | ConvertFrom-Json
$process = Get-Process -Id ([int]$saved.pid) -ErrorAction SilentlyContinue
if ($process -and $process.Path -eq $saved.path -and $process.StartTime.ToUniversalTime().ToString('o') -eq $saved.started) {
    Stop-Process -Id $process.Id
}
# A reused process ID or another application's Ollama process is never stopped.
