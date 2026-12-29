$ErrorActionPreference='Stop'
$projectRoot=Split-Path $PSScriptRoot -Parent
$toolRoot=Join-Path $projectRoot 'tools\ngrok'
New-Item -ItemType Directory -Path $toolRoot -Force | Out-Null
$binary=Join-Path $toolRoot 'ngrok.exe'
if (-not (Test-Path -LiteralPath $binary)) {
    $archive=Join-Path $env:TEMP ('safeplace-ngrok-'+[guid]::NewGuid().ToString()+'.zip')
    try {
        Invoke-WebRequest -Uri 'https://bin.equinox.io/c/bNyj1mQVY4c/ngrok-v3-stable-windows-amd64.zip' -OutFile $archive
        Expand-Archive -LiteralPath $archive -DestinationPath $toolRoot -Force
    } finally {
        if (Test-Path -LiteralPath $archive) { Remove-Item -LiteralPath $archive }
    }
}
& $binary version
if ($LASTEXITCODE -ne 0) { throw 'ngrok executable could not run.' }
