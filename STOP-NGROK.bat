@echo off
setlocal
cd /d "%~dp0"
set "SAFEPLACE_PYTHON=runtime\python.exe"
if not exist "%SAFEPLACE_PYTHON%" set "SAFEPLACE_PYTHON=.venv\Scripts\python.exe"
"%SAFEPLACE_PYTHON%" scripts\remote_access.py stop
pause
