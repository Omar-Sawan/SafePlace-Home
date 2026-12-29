@echo off
setlocal
cd /d "%~dp0.."
if exist "runtime\python.exe" (
  set "PYTHON_EXE=runtime\python.exe"
) else if exist ".venv\Scripts\python.exe" (
  set "PYTHON_EXE=.venv\Scripts\python.exe"
) else (
  echo Run scripts\setup_windows.ps1 first.
  pause
  exit /b 1
)
if not defined SAFEPLACE_PORT set SAFEPLACE_PORT=8000
if not defined SAFEPLACE_BIND set SAFEPLACE_BIND=0.0.0.0
"%PYTHON_EXE%" "%CD%\scripts\run_backend.py"
pause

