# Deployment
## Windows source package
Run setup_windows.ps1 from PowerShell, then start_windows.bat. The script creates a virtual environment, installs exact Python requirements, installs dashboard dependencies with npm ci when Node is available, builds assets and initializes SQLite. Existing data and saved settings are preserved.

The launcher waits for the health endpoint before opening the browser. SAFEPLACE_PORT and SAFEPLACE_BIND change its port and listening address. The state root defaults to the project folder. Settings saved in the dashboard persist in data/safeplace.sqlite3.

Windows x64 runtime packages include runtime/python.exe, dependencies and the production web assets. They launch directly and do not need a global Python or Node installation for local operation. A writable extraction directory and a browser are required. They include native Windows x64 modules and are intended for Windows 10/11 x64. This machine validates relocation and isolated-runtime startup. Another physical laptop still needs a transfer test.

## Raspberry Pi
The network bridge uses Python's standard library, so no pip installation is needed there. Copy raspberry-pi/network-service/bridge.py or the whole source package. Configure SAFEPLACE_DATA_DIR to the existing hardware log directory and SAFEPLACE_PI_TOKEN to a long random secret.

setup_pi.sh checks Linux and Python. If SAFEPLACE_EMBEDDED_DIR is set, it runs make in that original directory. It leaves calibration, data and existing service configuration intact. Actual embedded build targets and runtime services must be checked against the original repository.

For automatic installation, set SAFEPLACE_INSTALL_SERVICE=1 along with SAFEPLACE_DATA_DIR and SAFEPLACE_PI_TOKEN, then rerun bash scripts/setup_pi.sh as the normal Pi user. The script installs a dedicated bridge unit using sudo and preserves existing bridge unit/secret files.

For manual bridge startup setup, copy raspberry-pi/systemd/safeplace-bridge.service.example to a temporary editable file. Replace user and quoted paths with the real installation. Create /etc/safeplace-bridge.env containing SAFEPLACE_PI_TOKEN=YOUR_SECRET with root-only permissions. Install the edited unit at /etc/systemd/system/safeplace-bridge.service. In a Pi terminal run:

```sh
sudo systemctl daemon-reload
sudo systemctl enable --now safeplace-bridge
sudo systemctl status safeplace-bridge
journalctl -u safeplace-bridge -n 50
```

To stop the bridge use sudo systemctl stop safeplace-bridge. Keep the original physical alarm services managed by their existing units. The bridge service has no GPIO/I2C/IPC role.

## Phone networking
Use the same Wi-Fi, a compatible laptop hotspot, or routed Ethernet/Wi-Fi LAN. TCP 8000 on the laptop and TCP 8081 on the Pi must be reachable. Change ports consistently in settings and mobile connection URLs. Router guest isolation often blocks peers.

The Android project enables internet, network state, notification and vibration permissions plus cleartext traffic for this LAN prototype. Use TLS for production deployment. Pairing tokens authenticate clients, while plain HTTP leaves traffic readable to other network observers.

## Mobile build
Flutter SDK 3.50.1 / Dart 3.14 was used for analysis and tests. Dependencies are pinned in pubspec.yaml and pubspec.lock. Android requires SDK platform 37, compatible build tools and Java 17 or later as required by the included Gradle toolchain. The generated project uses AGP 9.3.1 and Java 17 compilation. Install the required SDK packages and accept licenses through Android tooling, then run build_android.ps1.

The APK script builds a release-mode demonstration artifact signed with the local development certificate. It separates compiler debug metadata into build/symbols and copies the installer to mobile/apk/SafePlace-Android.apk. Distribution through an app store needs your own release signing credentials. No private signing credentials are included.

For iPhone access, open the laptop LAN URL in Safari or Chrome. The dashboard remains hosted on the laptop.

Android 1.1 includes a user-started native foreground LAN monitoring service with lock-screen hazard notices, 60-second unconfirmed-alert reminders, confirmation and help-request actions. There is no cloud push. OS/network restrictions still affect delivery; reopen after reboot or force-stop. See ANDROID_ALERTS_1.1.md for permissions, battery settings and phone tests.

## Offline scope
The runtime ZIP bundles the laptop runtime and installed libraries. Its backend and browser dashboard can run with internet access absent. Native mobile building still needs its development toolchains and caches. Source-only ZIP setup downloads dependencies initially. Pi hardware access needs the original validated embedded project.

Use scripts/package_portable.ps1 for the source package. See scripts/build_offline_windows.py for reproducing the Windows x64 runtime distribution from an online development machine.
