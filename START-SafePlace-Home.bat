@echo off
setlocal
cd /d "%~dp0"
set "SAFEPLACE_PYTHON=runtime\python.exe"
if not exist "%SAFEPLACE_PYTHON%" set "SAFEPLACE_PYTHON=.venv\Scripts\python.exe"
if not exist "%SAFEPLACE_PYTHON%" (
  echo Run scripts\setup_windows.ps1 first, or use the complete Windows ZIP.
  pause
  exit /b 1
)
set SAFEPLACE_PORT=8010
set SAFEPLACE_BIND=0.0.0.0
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start_local_ai.ps1
"%SAFEPLACE_PYTHON%" scripts\check_existing_home.py
if errorlevel 2 (
  pause
  exit /b 2
)
if not errorlevel 1 (
  pause
  exit /b 0
)
call scripts\start_windows.bat
