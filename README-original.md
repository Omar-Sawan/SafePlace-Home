# Voice assistant upgrade 2.3

Android and web now support local push-to-talk. See [docs/VOICE_ASSISTANT.md](docs/VOICE_ASSISTANT.md).

# SafePlace Home 2.0

Connected sensor and automation upgrade 2.2: read [Pi and laptop setup](docs/EDGE_SETUP.md).
The new outbound Pi agent supports DHT11, water/flame inputs, fan/servo commissioning,
RFID access, local cooling rules and persistent timers. All outputs start uncommissioned.
Use the explicit demo mode to test the complete connection without hardware.

Local AI smart-home prototype: React dashboard, Flutter Android app, FastAPI,
SQLite, a local Qwen3 model and clearly labeled simulated home devices.

Start: double-click START-SafePlace-Home.bat. Open http://localhost:8010 and use
the pairing code in the server window. On the phone use the laptop LAN IP:8010.
Install mobile/apk/SafePlace-Home-Android.apk, then tap the robot icon on its Home screen.

The complete Windows package includes Python and a CPU-only local AI runtime.
Model weights are separate. Import the supplied model bundle or run SETUP-LOCAL-AI.bat
once after starting the application. No cloud service is used for inference.
The dedicated AI port is localhost:11436; other Ollama projects are left alone.

Read [the complete setup, use and transfer guide](docs/HOME_ASSISTANT.md).
Read [architecture and research sources](docs/HOME_ARCHITECTURE.md).
Read [test results and limitations](docs/HOME_TEST_RESULTS.md).

All doors, locks, AC and lights are simulated. Existing sensor pages remain.
No new physical actuator is claimed. Original Pi source/log mapping, hardware recovery
and actual phone notification testing still require the relevant physical devices.

Build/cache/SDK folders, personal data, local config and signing keys are excluded
from normal release packages. Original projects and databases are preserved separately.
# Remote dashboard access

SafePlace currently runs locally. The existing ngrok account/domain belongs only to Bank AI.
Shared-account switching is retired. A second account can be configured later with
`SETUP-NGROK.bat`; its isolated agent uses localhost:4048. See [remote setup](docs/REMOTE_ACCESS.md)
for the two connections and the Raspberry Pi service on your friend's network.


Fan and motion extension: [setup and interface limits](docs/FAN_AND_MOTION.md).
