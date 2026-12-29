Prototype command update: one Fan and one Door. Use Open the fan, Close the fan, Open the door or Close the door. Room names are no longer required. Legacy internal IDs are preserved for existing hardware bindings.

# SafePlace team hardware setup — Android 2.3.3

This package connects your team's Raspberry Pi to Omar's existing online server.
It includes the current Pi agent and new Android APK. The AI, voice recognition,
spelling correction and dashboard run on Omar's PC. Your friends do not need to
host the dashboard, download AI models or create another ngrok account.

## 1. Extract and open the dashboard

Extract the complete ZIP. Open this address on your laptop and Android app:

```text
https://YOUR-SAFEPLACE-DOMAIN
```

Ask Omar for the current dashboard pairing code. Install
`android/SafePlace-Android-2.3.3-Prototype.apk` over the old Android app, then pair
each phone separately. Existing paired phones should retain their connection.
Home Assistant → Voice options (sliders icon) → Microphone input selects the mic.
Connect a wired/USB headset and refresh the list if needed. Bluetooth availability
depends on Android. Record one short Arabic or English request, then Stop to send.
Transcribe only waits for Send. Unlock still requires confirmation.

## 2. Register your Pi

In the paired web dashboard open Home Assistant. Below the chat, expand
Register a Raspberry Pi. Choose a unique node ID, such as `team-ahmed-pi`.
Generate its separate Pi token and copy it privately once.

The Pi token is different from the browser pairing code and the ngrok authtoken.
Do not reuse another teammate's node or token. Do not revoke another team's Pi.

## 3. Copy SafePlace-Pi to the Raspberry Pi

Use your laptop to SSH into the Pi. GPIO hardware runs on the Pi, not directly
on a normal Windows laptop. Keep your existing sensor writer and calibrated logs.
Enable SSH on Raspberry Pi OS if needed. Find its home-network address on the Pi:

```bash
hostname -I
```

On Windows, open PowerShell in the extracted package folder. Replace PI_USER and
PI_IP with your actual Pi username and address:

```powershell
scp -r .\SafePlace-Pi PI_USER@PI_IP:~/
```

```powershell
ssh PI_USER@PI_IP
```

Alternatively transfer the folder by USB or another normal file-transfer method.
The Pi needs internet access to reach Omar's server.

## 4. Install the Pi dependencies

Run the following in the Pi terminal, not Windows PowerShell:

```bash
cd ~/SafePlace-Pi
sudo apt update
sudo apt install -y python3-venv
bash raspberry-pi/install-edge.sh
```

The first dependency installation needs internet. Keep `edge/` and
`raspberry-pi/` together. Recreate `.venv` when moving to a different OS or CPU.

## 5. Create a private configuration and test simulation

For a NEW installation only:

```bash
cp raspberry-pi/edge-config.example.json pi-config.json
cp raspberry-pi/demo-readings.example.json demo-readings.json
chmod 600 pi-config.json
nano pi-config.json
```

For an EXISTING installation, back up your private config and merge any new
settings; do not overwrite its token, wiring, calibration or state directory.

Set the following values in `pi-config.json`, using your real node ID and token:

```json
"server": "https://YOUR-SAFEPLACE-DOMAIN",
"node_id": "team-ahmed-pi",
"token": "YOUR_SEPARATE_PI_TOKEN",
"mode": "simulation"
```

These are fields inside the full example configuration, not a replacement file.
Leave the physical output flags disabled for the first software test. Then run:

```bash
bash raspberry-pi/start-edge.sh
```

Your node should become ONLINE in the dashboard with fresh timestamps roughly
every five seconds. Simulation readings are not hardware measurements.
For a deliberate demo, bind a simulation output in YOUR node's commissioning panel
and check the `edge_simulation` receipt. Coordinate shared logical-device bindings
with Omar; do not take a fan or door binding already used by another teammate.

## 6. Configure the real hardware

Stop the agent with Ctrl+C. Preserve a private backup, then install optional drivers:

```bash
cp pi-config.json pi-config.private-backup.json
bash raspberry-pi/install-edge.sh --hardware
nano pi-config.json
```

Use the actual verified BCM GPIO numbers, not physical header numbers. Pins for
the added hardware were not supplied, so the example intentionally leaves them
null. Set `mode` to `hardware`, and enable only components actually connected.
Enable I2C or SPI on Raspberry Pi OS when the attached devices need them. Optional
hardware drivers may also need their documented Raspberry Pi OS system libraries.

| Component | Purpose / settings |
| --- | --- |
| DHT11 | `hardware.dht`: temperature/humidity; configure its data pin |
| HC-SR501 PIR | `hardware.pir`: motion alerts, warm-up and optional motion cooling rule |
| Rain plate + controller | `hardware.water`: verified digital signal pin/polarity |
| Flame module | `hardware.flame`: verified digital signal pin/polarity |
| Fan + your switch | `hardware.fan`: ON/OFF only, control pin, actual switch type/polarity and commissioning |
| Servo model door | `hardware.servo`: signal pin, power, safe angles/pulse limits and commissioning |
| RC522 + tags | `hardware.rfid`: SPI/wiring checks; enroll authorized tags in dashboard |
| MQ-5, ADS1115, ADXL345 | Keep the original calibrated writer; set `legacy_data_dir` to its fresh telemetry CSV folder |
| Original LED, buzzer, test button | Preserve their alarm/test wiring and avoid GPIO conflicts |

For the fan, read `docs/FAN_AND_MOTION.md`. Identify your actual switching module,
verify its voltage, load rating, GPIO compatibility and polarity, then configure
`switch_type`, `active_high`, `electrical_verified`, `enabled` and `commissioned`.
Never connect the fan motor load directly to GPIO. Verify the fan supply and servo
power/common ground. Check implicit I2C/SPI pin reservations as well as explicit pins.
There is no fan speed control or RPM/rotation feedback in this setup.

The original calibrated MQ-5/ADS1115/ADXL345 writer was not supplied as complete
source for this upgrade. This package does not reconstruct that writer or its
calibration. Retain your existing program; without compatible fresh logs those
readings remain unavailable. `docs/HARDWARE.md` is the original hardware reference,
not a complete pin assignment for the newer sensors.

## 7. Start hardware mode and commission each output

```bash
bash raspberry-pi/start-edge.sh
```

Verify YOUR node is online in hardware mode with fresh measurements. In its web
panel expand Commission one physical output. Bind `living-ac` to `fan`, and ONE
appropriate door/lock role to `servo`. Other unbound devices remain simulated.
With multiple team nodes, agree with Omar which Pi owns each shared logical device.
Select the legacy gas/vibration monitoring source only for the agreed source node.

Test fan ON/OFF and servo travel individually on the low-voltage prototype.
A Pi acknowledgment confirms an output command, not measured fan rotation or
door position. Do not enable RFID movement until its servo role/tag policy is ready.

## 8. Test rules, voice and timers

Enable approved cooling on your node and save the rule. Defaults request ON above
28°C and OFF below 26°C, with the configured hold and minimum-switch intervals.
Start with motion requirements disabled, then test optional recent-motion and
no-motion policies. No motion does not prove a room is empty. Manual fan commands
create a temporary override; End manual override resumes the approved rule.
Gas/flame indications block new fan starts; the fan is for comfort cooling.

Examples:

```text
Turn on the fan
Turn off the fan after 15 minutes
Close the door
شغل المروحة
اقفل الباب
```

AC means this project's fan. Inspect Command history, Schedules and Pi receipts.
The host's improved local recognition and common spelling correction work with
the new APK; unclear action/device/time requests still ask for clarification.
Test real Arabic/English speech, phone notifications and locked-screen sound on
the team's phones. See the included Android and voice guides for details.

## 9. Keep the connection available

Keep the Pi agent running. A systemd example is included under
`raspberry-pi/systemd/`; replace its username/paths and test before enabling it.
Omar's PC must stay awake with SafePlace, local AI/Whisper and its existing ngrok
tunnel running for remote voice and manual commands. No extra Pi tunnel or friend
ngrok account is needed: the agent connects outbound to the host's `/ws/pi` endpoint.
Accepted Pi timers/cached rules can run locally during an outage; new remote
requests cannot reach an offline Pi.

Never share `pi-config.json`, private backups, `edge-data/` or tokens in a new ZIP.

## Optional software-only demo on a Windows laptop

Install Python 3.10+ if needed. In PowerShell inside `SafePlace-Pi`:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r raspberry-pi\requirements-edge.txt
Copy-Item raspberry-pi\edge-config.example.json pi-config.json
Copy-Item raspberry-pi\demo-readings.example.json demo-readings.json
notepad pi-config.json
```

Register a separate demo node and set its server/node/token as in step 5. Leave
mode as simulation. Start it with:

```powershell
.\.venv\Scripts\python.exe -m edge.agent --config pi-config.json
```

This tests connectivity and simulated commands; Windows does not run Pi GPIO.
Dashboard/AI hosting on a friend's laptop needs a separate complete host package.
