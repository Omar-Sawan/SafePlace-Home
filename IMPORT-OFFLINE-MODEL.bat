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
set "MODEL_BUNDLE=%~1"
if not defined MODEL_BUNDLE if exist "%~dp0..\SafePlace-Home-Model.zip" set "MODEL_BUNDLE=%~dp0..\SafePlace-Home-Model.zip"
if not defined MODEL_BUNDLE set /p "MODEL_BUNDLE=Paste the full path to SafePlace-Home-Model.zip: "
set "MODEL_BUNDLE=%MODEL_BUNDLE:"=%"
"%SAFEPLACE_PYTHON%" scripts\model_bundle.py import "%MODEL_BUNDLE%"
if errorlevel 1 (
    echo Model import failed. Read the error above; no AI success is claimed.
) else (
    echo Model verified and imported. Start SafePlace Home.
)
pause
