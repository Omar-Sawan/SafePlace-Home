@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\stop_windows.ps1"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\stop_local_ai.ps1"
pause
