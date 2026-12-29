@echo off
setlocal
cd /d "%~dp0"
if not exist pi-config.json (
  echo Copy raspberry-pi\edge-config.example.json to pi-config.json first.
  echo Set your server, node_id, and separate Pi token. Leave simulation mode enabled.
  pause
  exit /b 1
)
runtime\python.exe -m edge.agent --config pi-config.json
pause
