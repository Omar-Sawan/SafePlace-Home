@echo off
setlocal
cd /d "%~dp0"
set "SAFEPLACE_PYTHON=runtime\python.exe"
if not exist "%SAFEPLACE_PYTHON%" set "SAFEPLACE_PYTHON=.venv\Scripts\python.exe"
echo Shared ngrok switching has been removed.
echo Use your original Start Bank AI Online desktop shortcut.
echo No tunnel, account or application has been changed.
pause
