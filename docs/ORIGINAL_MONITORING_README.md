# SafePlace
SafePlace is a local environmental monitoring prototype with a React browser dashboard, a Flutter phone app, a FastAPI server, SQLite history, a deterministic simulator, and a read-only Raspberry Pi file bridge.

## Current delivery
The local simulation system runs without a Raspberry Pi. The desktop dashboard is also usable through the phone's browser. A separate Flutter Android application is included. iPhone users access the local web dashboard in Safari or Chrome.

The original SafePlace_Pi_v0.1 C++ repository, sample hardware logs and prototype PDF were unavailable. The Pi adapter implements the schema described in the requirements. Its field mapping must be verified against the original files before hardware integration. Existing sensor processes, System V queues, GPIO and calibration files are outside this application's control.

The Android release APK has been built and its signature verified. Install the included mobile/apk/SafePlace-Android.apk on an Android phone. iPhone users use the local browser dashboard. See docs/TESTING.md for verification results.

## Start on Windows
Use a folder you can write to, such as a folder under Documents. The project can live in a path containing spaces.

### Included Windows x64 runtime distribution
If your download contains a runtime folder, extract the whole archive and double-click scripts/start_windows.bat. The bundled runtime and built dashboard run without dependency downloads. This distribution runs the laptop backend and browser dashboard. Building the native phone app requires the Flutter and platform development tools.

### Portable source distribution
Install Python 3.14 x64. Node.js 22.12 or later is needed to rebuild the dashboard. A built dashboard is included.

In Windows PowerShell, open the SafePlace folder and run:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup_windows.ps1
.\scripts\start_windows.bat
```

A browser opens when the server is ready. Enter the pairing code shown in the server terminal. Each startup generates a code for pairing additional clients. Already paired clients retain their access.

Open http://localhost:8000 on the laptop. The server prints network addresses, and Settings lists candidate LAN URLs for the phone. Choose the address for the Wi-Fi or hotspot shared with the phone.

Keep the server terminal open. Press Ctrl+C there for graceful shutdown. The stop_windows.bat script can stop a server launched by the provided launcher.

## Try simulation
1. Open Settings. The default source is Simulation.
2. Select gas leak, then Start scenario.
3. Open Overview or Gas Monitoring. The sensor response rises and the gas alarm event appears.
4. Select recovery or use Recover to normal in Settings. The alarm clears and both transitions stay in history.
5. Repeat with strong shaking, gradual tilt, tilt alarm, multiple hazards, sensor failure, warm-up, missing calibration and alarm test.
6. Try stale and disconnect, then recover. Stale readings keep their timestamps and receive an unavailable label.

Simulation generates demonstration records and persistence forecasts on the laptop. It never calls GPIO or controls the real alarm. Hardware mode never falls back to simulation.

## Dashboard pages
- Overview shows source, connection freshness, physical outputs, live measurements, charts, forecasts and recent events.
- Gas Monitoring shows measured voltage, baseline delta, readiness, conditioning and gas event history. Voltage is a sensor response. Gas type is unknown and concentration is unavailable.
- Earthquake and Vibration shows acceleration axes, RMS, peak and recent source statistics. Strong shaking has an unconfirmed origin.
- Structural Tilt shows saved-reference validity, measured tilt, threshold and forecast. Motion-invalid tilt stays unavailable.
- Forecasting and Analytics shows source forecast metadata, history comparisons, measured trends and gas event duration statistics.
- Alerts and Events offers search, date range, sorting, active alerts, clear events, event details and acknowledgment. Acknowledgment records UI review.
- Historical Data provides time ranges, charts, sensor availability and CSV/JSON downloads. Queries and exports support pagination through the API.
- Device Health exposes the sensor and storage flags reported by the source, device uptime, output state and available IPC analysis counts.
- Settings configures the source, Pi address, token, timeouts, retention, theme and simulation controls.

## Phone browser
Connect the phone to the same LAN, open the laptop's LAN URL, and enter the same pairing code. Browser data uses the same authenticated WebSocket connection as the laptop. Keep the page open to see updates.

## Flutter phone app
Install Flutter 3.50.1 stable or a compatible SDK with Dart 3.14, and add flutter/bin to PATH. Install Android SDK platforms 35, 36 and 37.0, build tools 36.0.0/37.0.0, NDK 28.2.13676358 and CMake 3.22.1 using Android Studio. Keep the SDK path free of spaces or use its Windows short path alias. Accept the required SDK licenses yourself, then run flutter doctor.

Windows PowerShell:

```powershell
.\scripts\build_android.ps1
```

The included installer is mobile/apk/SafePlace-Android.apk. Transfer it to an Android phone, open the file and follow Android's installation prompts. The build script recreates it in release mode, signs it with the local development certificate and separates debug symbols into mobile/build/symbols. Installation and notification delivery on a physical phone remain pending device testing.

On the app's connection screen, enter http://LAPTOP_IP:8000 and the terminal pairing code. Test server connection checks reachability. The app saves the address and pairing token.

Bottom navigation provides Home, Sensors, Alerts, History and Settings. Sensors contains gas, vibration and tilt views plus a forecasting screen. Settings includes theme, sound, vibration, notification permission, server connection, source controls and device health. Alerts open a detail view with Confirm alert and Request help actions. History supports preset periods and custom dates.

Start background monitoring from mobile Settings and allow Android notifications. A native foreground service polls the laptop while the phone is locked and repeats unconfirmed hazard notifications about every 60 seconds. Confirm alert records review on the laptop; Request help logs a message in the laptop dashboard inbox. Notification actions retry after connection failures. Android permissions, battery optimization, sound settings and network availability still control delivery. See docs/ANDROID_ALERTS_1.1.md for setup and the phone acceptance test.

On iPhone, open the laptop LAN URL in Safari or Chrome. The phone and laptop must share a reachable local network. No native iPhone build is required.

## Connect a Raspberry Pi
Obtain the existing SafePlace_Pi_v0.1 repository and verify its real CSV headers, event records, analysis fields and schema version against docs/API.md. Use the existing hardware configuration and alarm services.

Raspberry Pi terminal, from the SafePlace folder:

```sh
export SAFEPLACE_EMBEDDED_DIR=/path/to/existing/SafePlace_Pi_v0.1
bash scripts/setup_pi.sh
export SAFEPLACE_DATA_DIR=/path/to/existing/SafePlace_Pi_v0.1/data/hardware
read -rs -p "Bridge token: " SAFEPLACE_PI_TOKEN; echo
export SAFEPLACE_PI_TOKEN
bash scripts/start_pi.sh
```

Choose a long random bridge token and enter the same token in dashboard Settings. Set Pi URL to http://PI_HOSTNAME_OR_IP:8081, choose Hardware and save. Test saved Pi connection checks the bridge. A successful HTTP response can still contain missing telemetry, which the dashboard labels unavailable.

The bridge only reads existing log and analysis files. It never consumes the System V IPC queue, changes alarm thresholds, calibrates sensors, or controls physical outputs. The original alarm service must remain running independently. Hardware-mode integration remains unverified until the original source and hardware logs are available.

## Move to another laptop
For source code, send SafePlace-portable.zip. Run setup on the destination to install dependencies. For a Windows x64 package containing runtime/, extract and launch directly. Keep the whole folder together. Each installation creates its own database and pairing clients in data/.

To migrate history privately, stop the server before copying data/. This also transfers paired-client access. For a clean installation omit data/ and local config/settings.json.

To create a fresh source ZIP:

```powershell
.\scripts\package_portable.ps1
```

## Configuration
Initial defaults come from config/settings.json if present, otherwise built-in defaults. setup_windows.ps1 creates that file from settings.example.json. Once settings are saved through the UI they persist in SQLite and take precedence over the initial file.

SAFEPLACE_PORT controls the laptop port, SAFEPLACE_BIND the listening interface, and SAFEPLACE_ROOT the local configuration/state root. Example in Windows PowerShell:

```powershell
$env:SAFEPLACE_PORT = '8010'
.\scripts\start_windows.bat
```

The mobile server address must use the same port. Pi port defaults to 8081 and is configurable through SAFEPLACE_PI_PORT. Settings contains sample interval, timeout, reconnect delay, stale threshold and retention days.

## Tests
From the project root in Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
Set-Location mobile
flutter analyze
flutter test
```

See docs/TESTING.md, docs/DEMO_GUIDE.md and docs/TROUBLESHOOTING.md.

## Network and prototype limits
Use a trusted private LAN. Allow incoming laptop TCP 8000 and Pi TCP 8081 on private network firewall profiles when needed. Guest Wi-Fi client isolation can block device-to-device connections. Local HTTP and WebSocket tokens travel without encryption. The native mobile projects permit HTTP for this LAN demonstration. Router port forwarding is unnecessary.

This university prototype displays environmental sensor responses and source alarm states. Physical calibration and sensor validation are required. The local implementation does not independently satisfy a separate university cloud-interface requirement. Cloud integration remains an optional future adapter. Statistical forecasts are labeled by their actual method.

## Project contents
```text
SafePlace/
  backend/app/           API, schema validation, SQLite and source polling
  backend/tests/         backend and bridge tests
  dashboard/src/         React, TypeScript, Tailwind and Recharts
  dashboard/dist/        production assets served by FastAPI
  mobile/lib/            Flutter screens, networking and charts
  mobile/android/        Android platform project
  mobile/test/           parsing, networking and phone layout tests
  raspberry-pi/          read-only file bridge and service template
  simulator/             deterministic scenarios
  scripts/               setup, start, stop, build and packaging
  config/                initial settings template
  docs/                  architecture, API, deployment and demo guidance
  data/                  generated local database and runtime state
```

## Android 1.1 background alerts and responses

Install the updated laptop server together with the APK. See [setup and phone test](docs/ANDROID_ALERTS_1.1.md) for background monitoring, audible missed-alert reminders, confirmation and server help requests.
