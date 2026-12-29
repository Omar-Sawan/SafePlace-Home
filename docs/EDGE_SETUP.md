CURRENT FAN SETUP: ON/OFF only. Read FAN_AND_MOTION.md for the replacement-switch commissioning steps; previous PWM/RPM instructions are superseded.

# SafePlace connected hardware software 2.2

## What to send
Send SafePlace-Complete-With-AI.zip for a standalone Windows laptop with the local AI
model included. It is large because the model is about2.5GB. SafePlace-Home-Windows-x64.zip
contains the software without the model; the separate model ZIP is also available.
Send SafePlace-Pi-Edge.zip to the person installing the Raspberry Pi software.
The Android APK is inside the Windows package under mobile/apk.

The software is ready for installation and commissioning. Physical wiring, driver
installation on Raspberry Pi OS and actual fan/servo/sensor behavior have not been tested
because no hardware is connected to this development laptop.

## Laptop installation
1. Extract the full Windows folder into a writable directory, such as C:\SafePlace-Home.
2. If using the complete bundle, drag SafePlace-Home-Model.zip onto IMPORT-OFFLINE-MODEL.bat
   inside SafePlace-Home. For a separate model bundle use the same procedure.
3. Start START-SafePlace-Home.bat. Open http://localhost:8010 and pair using its displayed code.
4. The Android application uses http://LAPTOP_LAN_IP:8010 on the same network, or your
   own HTTPS dashboard domain when remote. Pair each client separately.
5. The new Pi panel is on Home Assistant, above chat. The phone has an expandable
   Pi sensors and automations card. Web commissioning controls are intentionally explicit.

Your working laptop's ngrok credentials, pairing tokens and database are excluded from
all packages. Another laptop must configure its own ngrok account if it needs public
hosting. Do not copy Bank AI's credentials or reuse its reserved domain.

## Use Omar's host without hosting on a mate's laptop
Open the current SafePlace HTTPS link and pair. Register the Pi in its web dashboard.
The Pi connects OUTBOUND to this same server using /ws/pi; an extra public Pi tunnel is
not needed. Omar's PC and ngrok must remain online for remote chat and manual commands.
Never expose Ollama or the database to the internet.

## Register and connect the Pi
1. On the paired web dashboard expand Register a Raspberry Pi. Choose a unique node ID,
   for example safeplace-pi. Generate its separate token and copy it once privately.
2. Extract SafePlace-Pi-Edge.zip. Keep edge/ and raspberry-pi/ together at its root.
3. Raspberry Pi OS needs Python3.10+ and python3-venv. In a terminal at the extracted root:

```bash
bash raspberry-pi/install-edge.sh
cp raspberry-pi/edge-config.example.json pi-config.json
cp raspberry-pi/demo-readings.example.json demo-readings.json
```

Edit pi-config.json: set server to your laptop's HTTPS base URL, node_id to the registered
ID, and token to its generated Pi token. It is NOT the browser pairing code or ngrok
account authtoken. Keep mode=simulation for the first software test. Restrict the file:

```bash
chmod 600 pi-config.json
bash raspberry-pi/start-edge.sh
```

The Pi panel should show an online simulation node. The agent uses a heartbeat roughly
every5seconds, reconnects with backoff and caches local rules, tags, timers and events.
Keep its system clock synchronized for command expiry. An optional systemd example is
included; replace the user/path and test manually before enabling it.

## Test without hardware
The full Windows package includes START-Pi-Demo.bat. Create pi-config.json and
demo-readings.json using the examples above, register a separate demo node and run the
batch file. Its server can be http://127.0.0.1:8010 when on the same laptop.

In the web Pi panel expand commissioning and choose Bind DEMO fan for software testing.
This explicitly labels the registered fan/AC edge_simulation. Chat commands such as
Turn on the fan then travel through the real backend/Pi protocol to the simulated agent.
The acknowledgment is not proof of physical operation.

Edit demo-readings.json while the agent runs to test29°C,25°C, water and possible-flame
indications. The file is reloaded each sample. Enable cooling in the web/Android panel.
With default settings: above28°C for15seconds requests fan ON; below26°C for15seconds
requests OFF, with at least30seconds between rule switches. Manual fan commands create
a15minute override. End manual override resumes the approved rule. Gas/flame indications
block automatic cooling and new fan-start commands; the ordinary fan is not a gas response.

## Commission actual hardware
First verify the exact module identity, wiring, power and output polarity with the mate
who assembled it. In pi-config.json set mode=hardware, configure only the components
actually present, and set their enabled flags. Fan/servo/LED/buzzer also need commissioned=true.
All output flags default false and every pin is null. No physical pins are guessed.

Install optional drivers on the Pi:

```bash
bash raspberry-pi/install-edge.sh --hardware
```

DHT11: configure its BCM data pin; the driver samples every3seconds and failed reads become
unavailable. Water and suspected flame inputs use digital levels, configurable active_high
and pull_up. Confirm the controller's signal voltage and model before connecting.

Fan: configure a GPIO CONTROL pin through a suitable driver and power supply. Never connect
a motor load directly to GPIO. The existing2N2222 is not automatically approved for this fan.
Servo: use a suitable supply/common ground and verify pulse widths and angle limits on the
demonstration mechanism. Initial PWM is detached; startup does not deliberately unlock it.
Minimum movement spacing is2seconds. Without a feedback sensor the state is only commanded.

RC522: uses the SimpleMFRC522 SPI driver and its board defaults. Verify SPI enablement,
reader reset pin, 3.3V logic and exact board wiring before enabling it. Do not allocate
SPI pins/reset to other components. Existing I2C devices and LED/buzzer/button must also
retain nonconflicting pins. Software rejects duplicate explicitly configured GPIO pins,
but a knowledgeable person must check implicit SPI/I2C reservations and power wiring.

Existing MQ-5/ADS1115/ADXL345: preserve the original sensor writer/calibration/alarm process.
Set legacy_data_dir to its existing directory of telemetry-*.csv files. The new agent merges
fresh supported fields, including dotted alarm columns. The old read-only bridge remains
available for its original monitoring interface. Original embedded drivers were not supplied;
this upgrade cannot reconstruct their calibration or pretend to verify them. Gas concentration,
gas identity, confirmed earthquakes and structural safety are not inferred from raw readings.

Restart the agent after changing hardware configuration. Check its diagnostics and fresh
measurements. Only then use Bind living-ac->fan or ONE door/lock->servo on the web dashboard.
One physical servo cannot be registered as independent doors, windows and locks. Unbound
home devices remain the original simulation. Other registered devices are not invented.

## RFID access
Present a tag and inspect its SHA256 identifier in access events. In the web RFID panel,
enter that identifier and a readable name, then select Authorized to enroll or clear it to
revoke. Tag policy syncs at the next heartbeat; offline revocation cannot instantly reach
the Pi. Enable rfid_access_enabled locally only after commissioning the servo role.
Authorized access opens the model servo, then returns after servo_return_s. Unknown tags
are logged without movement; repeated reads are debounced10seconds. Remote unlock through
the chatbot/manual UI requires explicit confirmation. This is an educational access demo.

## Automation and chat
Use the web/phone rule controls to enable/disable cooling and edit thresholds. Supported
chat shortcuts include Enable automatic cooling, Disable automatic cooling and Set cooling
rule to30. Multiple registered nodes require choosing a specific node in the rule panel.
These are visibly validated policy operations, not unrestricted language-model GPIO actions.
Ask What should I wear?, What is the temperature?, or الجو عامل ايه for sensor-grounded
recommendations. Rain/water and possible flame readings are available in the Pi panel.

Clothing advice describes conditions NEAR the DHT11: below20°C suggests a layer, above28°C
suggests lighter clothing, and humidity>=70% suggests breathable fabric. Water on a plate
suggests checking outside. There is no invented outdoor forecast or external weather API.

The local AI interprets registered commands; the backend validates allowed actions. AC,
air conditioner,fan and المروحة refer to living-ac. Create/cancel/edit timers in the shared
interfaces. Unbound simulation timers require the laptop; accepted Pi timers persist on
the Pi and can finish offline. Hardware timers must first reach an online Pi. Cancelling
or editing requires that Pi online; cancellation acknowledgment may arrive later.

## Failures and truthfulness
Pi disconnection makes bound devices offline and expires queued commands. Commands are
deduplicated and time-limited. A crash during an output command is recorded as uncertain/
failed, without replaying the movement. The agent stores up to2000 local events and5000
receipts; server events retain30days. Acknowledgment means an output command was applied,
not that a fan spun or a door reached position. The UI never upgrades that to feedback.

Local temperature rules, authorized cached RFID behavior and accepted timers continue
when internet/laptop/ngrok fail. Missing temperature suspends comfort decisions and holds
the previous output; it does not silently interpret missing data as normal. Existing
independent physical alarm services must be preserved. Battery rules/notification permission
and actual locked-phone sound still need testing on a physical Android phone.

## Data and backup
Laptop data: data/safeplace.sqlite3, migrations1..4. Pi data: configured state_dir/edge.sqlite3.
Times are UTC in storage, local in the UI. Back up databases while stopped or using SQLite
backup. Existing pre-upgrade source and database backups are under development/backups on
the development laptop and are excluded from transfer ZIPs. Never share pi-config.json,
edge-data/, data/, ngrok credentials, Android signing keys or enrolled private data.

Fan/PIR/RPM extension: see FAN_AND_MOTION.md before choosing motor wiring.
