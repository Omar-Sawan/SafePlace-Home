# Installed Extras test page

Open the current SafePlace dashboard, refresh when convenient, and select Extras test
below Device Health. The same local/ngrok dashboard serves this build.

Installed without restarting the backend. Existing hashed assets remain available for
already-open sessions. Existing monitoring, chat, voice, schedules and control code were
preserved; the new page uses the existing authenticated GET /api/edge/state endpoint.

Includes PIR, rain/water plate, temperature, humidity, infrared/possible flame, RFID scan,
vibration RMS and tilt tiles, recent activity, node selection, refresh, optional full screen
and reported power diagnostics. It adapts the inline sensor display in pi8_camera.py from
the uploaded iot project.zip. It does not provide an actual camera/video feed.

The page issues no device commands, changes no rules and starts no hardware programs.
No original GPIO demo or nested C++ project was installed. Current readings require
fresh Pi telemetry; missing/stale values stay unavailable. Previous events remain visible.
Older multi-node events without node IDs are explicitly labeled shared history.
Demo highlight thresholds do not set physical alarms or reset tilt calibration.

Verification: six focused source tests passed; staged TypeScript/Vite build passed;
production index/assets returned HTTP 200; live browser navigation opened Extras and
preserved the assistant/voice controls. The backend PID remained 29120 during installation.
Full-screen browser support varies; the unsupported-browser fallback was tested.

Focused tests, from dashboard/: node --test tests/extras-model.test.mjs
Rollback snapshot: C:\IOT Project\SafePlace-Extras-Upgrade-2026-12-27\backup
Review later edits before using that historical snapshot.
