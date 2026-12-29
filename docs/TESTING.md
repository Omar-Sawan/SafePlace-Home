# Verification results
Verified on Windows x64 with Python 3.14.0, Node 24.19.0, Flutter 3.50.1 and Dart 3.14.0. The original C++ repository and physical hardware were unavailable.

| Check | Result |
|---|---|
| Backend tests | 33 passing |
| Production React/TypeScript build | Passing |
| Flutter static analysis | Passing |
| Flutter unit, service and screen tests | 6 passing |
| Flutter client against actual FastAPI server | Passing in a separate integration run |
| Source setup from another folder containing spaces | Passing after fixing PowerShell quoting in database initialization |
| Bundled Python with an empty PATH in another folder | Startup, production assets, pairing and WebSocket passing |
| Desktop browser verification | Pairing, live gas event, shaking, invalid tilt, recovery and all nine pages checked |
| Responsive browser layout | Checked at 390 × 844 with no horizontal overflow |
| Android release APK | Build passed; signature, package identity, CPU architectures and notification icon checked |
| Physical Android notifications | Pending device installation and permission testing |
| Original embedded regression tests | Blocked by unavailable original source |
| Real sensor measurements and independent physical outputs | Pending hardware validation |
| Second physical Windows laptop | Pending transfer test |

Backend tests cover every listed scenario, alarm starts/clears, unsupported schemas, null sensors, invalid timestamps, missing alarm states, malformed analysis, SQLite restart persistence, reset sequence identities, source separation, event deduplication, acknowledgment, exports, settings, pairing, WebSocket authentication, stale forecasts, Pi link disconnect/reconnect, partial CSV/JSONL writes, rotation/truncation and historical cursor paging.

Mobile tests check unavailable values, invalid tilt during shaking, server addresses, protocol decoding, client caching, notification deduplication callbacks, automatic reconnection and phone layout/navigation. The integration test runs the actual Dart SafePlaceClient against FastAPI and checks pairing, WebSocket gas activation, one notification callback, history, acknowledgment and clearing. Notification callbacks in these tests replace the operating-system notification plugin. Physical notification delivery remains unverified.

The source setup test runs the actual Windows PowerShell setup script in a copied path containing spaces. Its initial run found a quoted -c initialization command that Windows PowerShell changed. The corrected setup invokes backend/database/initialize.py and completes successfully.

The offline runtime test uses the official embedded Python and bundled packages, with PATH empty and no global Python lookup. It exercises local simulation, HTTP and WebSocket. Normal application operation uses local assets and LAN endpoints. Network adapters were left enabled during this test. A browser and Windows system libraries remain necessary. Native mobile compilation and first-time source installation need their own dependencies.

The build emits a Vite advisory about a JavaScript chunk larger than 500 kB. Backend tests emit a Starlette notice recommending httpx2 for future TestClient versions. Both checks pass with the locked dependencies.

## Repeat checks
From the project root in Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\scripts\build_dashboard.ps1
Set-Location mobile
flutter analyze
flutter test
```

The mobile integration test is skipped unless SAFEPLACE_TEST_SERVER and SAFEPLACE_TEST_PAIR are provided as Dart defines. Run an isolated backend in a separate terminal with a temporary SAFEPLACE_ROOT and SAFEPLACE_PAIR_CODE, then run:

```powershell
flutter test --dart-define=SAFEPLACE_TEST_SERVER=http://127.0.0.1:8000 --dart-define=SAFEPLACE_TEST_PAIR=YOUR_TEST_PAIR_CODE
```

Use the code for that test server. The integration scenario creates simulation records and changes its selected scenario, so use a disposable test state directory.

For browser checks, launch the production backend, pair through the UI, exercise scenarios and navigate each page. Test a physical mobile device on the same Wi-Fi after a native platform build. Run the original C++ tests on the Pi when the repository is provided.

## Android 1.1 update

See ANDROID_BUILD.md for the current 39 backend, 8 Flutter, 3 native policy and live-server integration results. Phone notification delivery remains pending physical device testing.
