@echo off
cd /d "%~dp0"
set "SAFEPLACE_PYTHON=runtime\python.exe"
if not exist "%SAFEPLACE_PYTHON%" set "SAFEPLACE_PYTHON=.venv\Scripts\python.exe"
if not exist "%SAFEPLACE_PYTHON%" (
  echo Run scripts\setup_windows.ps1 first, or use the complete Windows ZIP.
  pause
  exit /b 1
)
"%SAFEPLACE_PYTHON%" scripts\setup_ai.py
pause
