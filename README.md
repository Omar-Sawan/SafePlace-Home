# SafePlace Home

A team prototype for environmental monitoring and home control. A React dashboard and Flutter Android app share a FastAPI server, SQLite storage and a Raspberry Pi agent. Qwen3 interprets limited device requests. Whisper converts short recordings to text.

## Try it on a clean Windows machine

Install Python 3.12+, Node.js 22.12+, npm and Ollama. In PowerShell from the extracted project root run the following.

```powershell
.\scripts\setup_windows.ps1
.\.venv\Scripts\python.exe .\scripts\setup_voice.py
.\START-SafePlace-Home.bat
```

In a second window at the project root run the model installer.

```powershell
.\.venv\Scripts\python.exe .\scripts\setup_ai.py
```

Open http://127.0.0.1:8010 and pair using the host window. Use a separate test installation in simulation mode. Try “What devices are available?” then “Turn off the fan after 15 minutes”. Inspect Schedules. A simulated result confirms no physical motion.

## Project map

- backend/app contains HTTP routes, the assistant, validation, voice and persistent stores.
- dashboard/src contains browser screens, plotting, microphone capture and feedback.
- mobile/lib and mobile/android contain Flutter screens and Kotlin platform integration.
- edge is the Pi agent and automation policy. raspberry-pi provides installers, examples and the legacy monitoring bridge.
- team-reference contains the independent team C++ reference, Linux IPC and Pi experiments. It is not started by the Windows launcher.
- simulator generates demonstration readings. validation preserves the earlier isolated test rig with test-only fixtures and original workstation paths.
- docs contains earlier version-specific guides. Use the portfolio rebuild guide for the current package. The original README is retained as README-original.md.
- models and voice-runtime contain manifests and licensing. Install weights and runtimes separately.

## Evidence and limitations

The recorded software run reports 123 backend, 18 dashboard, 22 Flutter, 3 native and 34 readiness checks. Hardware behavior was emulated. English audio was synthesized. Physical calibration, the switching module, real Android notifications, remote device acceptance and Arabic speech quality require field checks.

Run Python tests against a separate data root. Review test configuration before enabling network integration. The standard Android build uses the developer debug signature. Keep the original signing key private.

## Credits and usage

Team project involving Omar Sawan and collaborators. The supplied Raspberry Pi examples and original C++ code are preserved as team reference. Qwen3 is a pretrained model from the Qwen team. Whisper and whisper.cpp provide speech recognition. See the bundled notices and individual dependency licenses. Confirm team rights and attribution before public redistribution.

