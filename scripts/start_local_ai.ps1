$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
try {
    $null = Invoke-RestMethod -Uri 'http://127.0.0.1:11436/api/version' -TimeoutSec 2
    Write-Host 'Using the existing SafePlace-local AI service.'
    exit 0
} catch { }
$binary = Join-Path $projectRoot 'ai-runtime\ollama.exe'
$installed = Get-Command ollama -ErrorAction SilentlyContinue
if ($installed -and $installed.Source) { $binary = $installed.Source }
$env:OLLAMA_MODELS = Join-Path $projectRoot 'models\store'
if (-not (Test-Path -LiteralPath $binary)) {
    Write-Host 'AI runtime missing. Install Ollama or use the complete Windows package. Manual controls remain available.'
    exit 0
}
$config = Join-Path $projectRoot 'config\ai-runtime.json'
if (Test-Path -LiteralPath $config) {
    $settings = Get-Content -LiteralPath $config -Raw | ConvertFrom-Json
    if ($settings.models_dir) { $env:OLLAMA_MODELS = $settings.models_dir }
}
$env:OLLAMA_HOST = '127.0.0.1:11436'
$env:OLLAMA_NUM_PARALLEL = '1'
$env:OLLAMA_MAX_LOADED_MODELS = '1'
$env:OLLAMA_NO_CLOUD = '1'
$state = Join-Path $projectRoot 'data'
New-Item -ItemType Directory -Path $state -Force | Out-Null
$process = Start-Process -FilePath $binary -ArgumentList 'serve' -WorkingDirectory (Split-Path $binary -Parent) -WindowStyle Hidden -RedirectStandardOutput (Join-Path $state 'local-ai-output.log') -RedirectStandardError (Join-Path $state 'local-ai-error.log') -PassThru
Set-Content -LiteralPath (Join-Path $state 'local-ai.pid') -Value $process.Id
Set-Content -LiteralPath (Join-Path $state 'local-ai-exe.txt') -Value $binary
Write-Host 'Started isolated SafePlace AI runtime on localhost:11436. Model setup/import is required once.'

@{pid=$process.Id;path=$binary;started=$process.StartTime.ToUniversalTime().ToString('o')} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $state 'local-ai-process.json')
