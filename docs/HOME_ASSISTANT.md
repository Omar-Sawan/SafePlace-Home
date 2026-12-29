# Voice upgrade 2.3

See [VOICE_ASSISTANT.md](VOICE_ASSISTANT.md) for push-to-talk on Android and web.
Windows/Complete releases include the separate local Whisper speech model.

# SafePlace Home 2.0

This upgrade adds a local AI home assistant to the existing environmental monitor.
The existing SafePlace installations and their databases were not overwritten.
The upgrade lives in `C:\IOT Project\SafePlace-Home` and uses its own database.

## Open the application

1. Extract the complete Windows ZIP if using a transferred copy.
2. Double-click `START-SafePlace-Home.bat` in the project folder.
3. Open `http://localhost:8010` on the laptop. Keep the server running.
4. Enter the pairing code printed in the server window.
5. On the phone use `http://LAPTOP_LAN_IP:8010`, on the same reachable network.
   Do not put localhost in the phone's connection field.
6. Install the Android 2.0 APK. On its existing Home screen tap the robot icon
   marked **Home Assistant**. Existing Sensors, Alerts, History and Settings remain.
   Existing app users must change their saved server URL to port **8010** and pair
   with this upgrade; port 8000 may still point to the original monitoring project.

The upgrade uses port 8010 so the previous prototype can remain available at 8000.
Private-network firewall access may be needed. No router port forwarding is used.

## Local model and fully offline use

The Windows distribution includes a **portable CPU Ollama runtime** and Python.
It does not include Flutter/Android SDKs, training tools or model weights.
The launcher reuses a SafePlace service already running on its dedicated port.
Otherwise it uses the installed Ollama executable when available, or the bundled CPU runtime on **127.0.0.1:11436**, never the public LAN.
The phone talks to the authenticated FastAPI backend, not directly to Ollama.

The model is **Qwen3 4B Q4_K_M**, pinned by digest in `models/models.lock.json`.
There is no paid API, model training or required internet connection during use.
The separate model bundle is about 2.5 GB because it contains the actual weights.

First setup with internet: start the application/runtime, then run
`SETUP-LOCAL-AI.bat`. It downloads and verifies the pinned model.

The default model store is models/store inside the extracted project. This laptop
uses the separate C:\IOT Project\SafePlace-Home-Models directory, selected in local
config/ai-runtime.json. That machine-specific file is excluded from release ZIPs.

First setup without internet: copy the Windows ZIP and separate model bundle to
the destination PC and extract the Windows ZIP. Drag SafePlace-Home-Model.zip onto
IMPORT-OFFLINE-MODEL.bat, or run the command below from the project folder:

```powershell
.\runtime\python.exe scripts\model_bundle.py import "D:\Transfer\SafePlace-Home-Model.zip"
```

Then run `START-SafePlace-Home.bat`. No model download is needed. The import checks
the pinned manifest and each SHA256-addressed blob. Keep `MODEL-LICENSE.txt` with it.

To use an existing Ollama model-store directory, copy
`config/ai-runtime.example.json` to `config/ai-runtime.json` and set `models_dir`
to that directory. An already running SafePlace AI service keeps its model-store location: stop it
before changing the setting. Other Ollama services are left alone. The launcher's stop script
never stops another application's Ollama process.

Export the installed pinned model for a friend:

```powershell
.\runtime\python.exe scripts\model_bundle.py export "D:\Transfer\SafePlace-Home-Model.zip"
```

## GPU and CPU profiles

Primary profile: one request at a time, 2,048 context tokens, 220 maximum output
tokens and at most 20 GPU layers. The rest may execute on CPU. Select CPU-only in
the dashboard's AI settings or the Android assistant's AI compute settings.

The included portable runtime contains CPU libraries only, to keep the normal
package compact and avoid GPU-driver dependencies. For acceleration install the
official Ollama application and the appropriate driver. The SafePlace launcher
starts an isolated service using that executable. The existing installed runtime on the development laptop was used for
GPU tests. CPU mode is functional but slower.

Observed memory/performance results are in HOME_TEST_RESULTS.md. Testing on an
8 GB GPU below a 4 GB budget is not the same as testing a physical 4 GB GPU.
Other programs also consume GPU memory. Use CPU mode if total usage approaches
4 GB; do not infer VRAM from the model's download size. Reserve roughly 6-8 GB of
free RAM for a comfortable CPU demonstration and several GB of model disk space.
Actual speed and memory depend on the destination computer.

## What to try

- `Close the living-room door`
- `Turn on the bedroom light`
- `Turn off the AC after 15 minutes`
- `اقفل باب الصالة`
- `طفي التكييف بعد ربع ساعة`
- `What is the current gas reading?`
- `Show me active alarms`
- `Which devices are offline?`
- `What actions are scheduled?`
- `Cancel the AC timer`

The five simulated home devices are two doors, a separate living-room lock, an
air conditioner and a bedroom light. Closing a door and locking it are separate
capabilities. No motor, relay, IR transmitter, smart lock or AC has been added.

## Pages and controls

- **Home Assistant:** chat, example requests, command receipts, runtime status and
  local AI settings. Results contain references to commands/schedules.
- **Rooms and devices:** filter by room, control a device, or simulate an offline
  connection. An offline device fails rather than replaying a stale command later.
- **Schedules:** create timers in minutes or demo seconds, view countdowns, cancel
  and reschedule pending jobs. Paired household clients share schedule controls; changes record the editing client.
- **Command history:** inspect status, simulated state verification and transitions.
- **Existing monitoring pages:** gas, shaking, tilt, forecasts, history, device
  health, alarm acknowledgement and phone help requests are preserved.

English and common Egyptian Arabic requests are supported. Mixed phrases such as
`طفي AC بعد 5 دقائق` are supported by the local intent path/command shortcuts.
If a room or device is ambiguous, the backend asks for clarification. Clarification
does not execute anything. Select a specific registered name in the next request.

The assistant's actions and status messages are built by the backend. Model text
is not accepted as proof of success. “State verified” refers to a saved simulated
state, not a measured physical movement. Unlocking requires an explicit button
confirmation that expires after two minutes. Unlocking cannot be scheduled.

## Schedules and phone notifications

SQLite stores the timer; the model does not keep time. The backend checks jobs
every half second. Closing the browser or locking the phone does not stop timers.
The laptop must remain running and awake. After restart a job at most 30 seconds
late can run; an older job expires and must be re-armed. The simulated device state
change and receipt are one database transaction, so a retry does not repeat a
completed logical action.

Start background monitoring in the Android app's existing Settings and allow
notifications, sound and background battery use. Existing hazard reminders remain.
Home action outcomes, failures, expired schedules and simulated offline-device
updates also produce deduplicated notifications while the service is monitoring.
Android/DND/battery/network restrictions still apply. Physical locked-phone sound
has not been tested on an attached phone. No native iOS installer is included;
iPhone users use the browser dashboard.

## Database, migration and sharing

All application records live in `data/safeplace.sqlite3`. Migration 3 adds
home_devices, home_commands, home_schedules, home_chat and home_settings alongside
the original sensor records, settings, clients, acknowledgements and help requests.
Rooms are grouped from registered device metadata. Chat retention defaults to
30 days and is configurable. The existing source-event log retention still applies.

For migration, stop both servers. Back up the entire OLD data folder first. In a
fresh extracted upgrade folder, before first startup, privately copy the old data
folder and any local configuration into that upgrade. Startup adds the new tables
without deleting existing records. Do not overwrite an upgrade database that
already has useful new records. The two copies are not automatically merged.

Normal release ZIPs exclude data, tokens, local settings, model weights, signing
keys, build caches and SDKs. The model bundle contains only the pinned model's
manifest/blobs and license. Do not send a personal data folder with a public ZIP.
Windows releases include Python and the CPU AI runtime. Source releases require
development dependencies when rebuilding.

## Raspberry Pi foundation

The original read-only sensor bridge on port 8081 remains unchanged. Its schema
still needs checking against the original embedded C++ logs/source, which were not
present. Sensor processes, System V queue, safety alarms and calibration remain
independent of AI. No GPIO or safety threshold is changed by chat.

The separate `raspberry-pi/network-service/home_commands.py` provides an
authenticated **simulated** command-service foundation on port 8082. It requires
a separate token of at least 24 characters in SAFEPLACE_COMMAND_TOKEN. Run it from
the project folder using the Pi's Python environment after installing the backend
requirements. The laptop-side `backend/app/pi_home_adapter.py` demonstrates bounded
HTTP delivery with the same command ID and expiry. Neither is registered as a
commissioned physical actuator. They are provided for future integration; the
current app's registered home controls run in laptop simulation.

The Pi 3 B+, MQ-5, ADS1115, ADXL345, LED, buzzer and button are the original
hardware. The prior reported power fault remains unverified. We have not added
hardware or claimed that a door or AC physically moved.

## Short demonstration

1. Show the AI-ready status and the simulation labels.
2. Ask the assistant to close the living-room door; open its receipt/history.
3. Ask in Arabic to switch off the AC after 15 minutes; show the pending schedule.
4. Create a three-second demo timer; show the completed receipt and AC state.
5. Ask to unlock the lock; demonstrate the explicit confirmation step.
6. Simulate an offline device and show the failed command.
7. Switch AI to CPU-only or disable it on the web; manual controls/timers still work.
8. Show the existing gas simulation/alert history separately from home actuation.
