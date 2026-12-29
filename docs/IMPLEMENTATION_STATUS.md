# SafePlace Home 2.0 update

See HOME_ASSISTANT.md and HOME_TEST_RESULTS.md for current assistant features.
The original sensor prototype status is retained below. A pretrained local Qwen3
assistant is now implemented; forecasting remains a separate statistical baseline.
Physical actuators, cloud/email and trained anomaly detection remain unimplemented.

# Delivery status
## Implemented
The laptop backend, SQLite migrations/initialization, source polling, authenticated API, WebSocket feed, event acknowledgment, export, history, statistics, retention, settings and deterministic scenarios are implemented. The production React dashboard has all nine navigation pages, dark/light themes, measured charts, forecast display, health states and simulation controls.

The Flutter Android app includes its platform project, saved local connection, pairing, reconnection, cached-data labels, Home, gas/vibration/tilt views, a forecasting route, alerts/details/acknowledgment, historical charts/statistics, a device health route, Settings, themes and local notification calls. Its client is tested against the actual FastAPI backend on this Windows host.

The new Pi bridge, authenticated snapshot API, complete-line readers, bounded latest reads, historical CSV cursors and optional systemd setup are implemented. It reads files and has no GPIO, I2C or System V queue access.

Both a source ZIP and a Windows x64 distribution with a bundled Python runtime can be generated. The latter runs the local laptop application without dependency installation. Native phone builds remain separate.

## Integration that remains blocked
The supplied attachment contains requirements and example field names. The original SafePlace_Pi_v0.1 files and real data were absent. This prevents inspecting its C++ architecture, confirming its exact schema/alarm lifecycle and forecast fields, running its regression tests, building its existing services, and proving physical alarm independence. The adapter must be checked against that source before hardware demonstration.

No replacement embedded software was invented. The original source can stay in its own repository and be referenced with SAFEPLACE_EMBEDDED_DIR and SAFEPLACE_DATA_DIR. There is no new embedded src/ or Makefile claiming to be that missing project. The bridge service is an additional network layer.

The Android SDK and native tools have now been installed. The release APK builds successfully, and its signature and package metadata have been verified. The installer is included at mobile/apk/SafePlace-Android.apk. iPhone users access the local dashboard through Safari or Chrome.

Physical Android installation, notifications, background behavior and actual phone/laptop Wi-Fi synchronization still need device testing. The tested desktop browser phone viewport and Dart integration test cover software behavior available on this host.

## Bounded operations and other limits
Live messages include 120 samples and 100 events. The historical API/export supports 10,000 records per page, with offsets. Desktop history/statistics show their query cap. The mobile chart query loads at most 1,000 selected measurements. Active-event reconstruction scans at most the latest 10,000 events, while live hazard flags come directly from telemetry.

Each event JSONL file is read up to a 16 MiB tail. Original installations producing larger event files need a source-specific archive import. CSV records with embedded physical newlines require adapter extension. Telemetry history cursor backfill handles ordinary one-line CSV records, partial rows, append, truncation and rotation.

Android 1.1 uses a visible native foreground service to poll the paired laptop and notify while locked, subject to Android battery/permission/network restrictions. Missed alerts repeat until confirmed; help requests are stored on the laptop. Physical device delivery testing is still pending. HTTP/WS pairing is intended for a trusted LAN and has no transport encryption.

Source forecasts are displayed from the Pi analysis, subject to schema verification. Simulation uses explicitly labeled persistence forecasts. No earthquake prediction, unsupported gas concentration, building collapse prediction, SOME/IP, cloud integration or second hardware node is implemented. The local smart-home assistant is a pretrained language model, not a trained sensor anomaly detector. A separate required cloud-interface course deliverable remains outstanding.
