$ErrorActionPreference = 'Stop'
if (-not (Get-Command flutter -ErrorAction SilentlyContinue)) {
    throw 'Install Flutter stable and Android SDK, add flutter/bin to PATH, and run flutter doctor.'
}
$projectRoot = Split-Path $PSScriptRoot -Parent
Push-Location (Join-Path $projectRoot 'mobile')
try {
    flutter pub get --enforce-lockfile
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
    flutter analyze
    if ($LASTEXITCODE -ne 0) { throw 'Mobile analysis failed' }
    flutter test
    if ($LASTEXITCODE -ne 0) { throw 'Mobile tests failed' }
    flutter build apk --release --split-debug-info=build/symbols
    if ($LASTEXITCODE -ne 0) { throw 'APK build failed. Run flutter doctor and check the Android toolchain.' }
    $apkPath = 'build/app/outputs/flutter-apk/app-release.apk'
    New-Item -ItemType Directory -Force 'apk' | Out-Null
    Copy-Item -LiteralPath $apkPath -Destination 'apk/SafePlace-Android.apk'
    Write-Host 'Installable APK is at mobile/apk/SafePlace-Android.apk'
} finally { Pop-Location }
