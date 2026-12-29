# SafePlace Raspberry Pi software — v0.2

Hardware target: Raspberry Pi 3 Model B+, ADS1115 at 0x48, MQ-5 AO through
two equal 10 kΩ resistors, ADXL345 at 0x53, active buzzer through an NPN driver,
LED and test button. Application code is C++17. No dashboard, phone app, cloud
service, internet listener or automatic external notification is included.

## Physical prototype demonstration

For the current hardware tests, follow **`docs/PHYSICAL_DEMO.md`**. Version 0.2
adds an explicit uncalibrated demonstration profile and independent tilt
calibration. The normal profile keeps its conditioning gate. No readiness
claim is fabricated to enable a demo.

## Start here

1. Read `docs/FEATURES.md` for what the sensors can and cannot establish.
2. Build and run simulation. This touches no GPIO or I²C devices.
3. Check I²C detection and test the real button/outputs.
4. Condition the MQ-5, mount the accelerometer, and calibrate deliberately.
5. Tune the demonstration thresholds using real recordings.
6. Enable automatic startup only after manual hardware tests pass.

**Power reaches the breadboard immediately when its supply wires are connected
and the Pi is powered, even before the program starts. Software cannot prevent
a wiring short. Disconnect breadboard supply wires while preparing the OS.**

This is a university prototype, not a certified gas alarm, earthquake early-warning
system or structural assessment instrument. Example thresholds are not exposure,
flammability or building-collapse limits. Do not create gas leaks for testing.

## 1. Prepare Raspberry Pi OS

Use current Raspberry Pi OS Lite (64-bit) with SSH enabled, your own account
and Wi-Fi configured. Pi 3 B+ uses micro-USB power. These commands run in the Pi's
terminal, not in Windows PowerShell:

```bash
sudo apt update
sudo apt full-upgrade -y
sudo apt install -y build-essential linux-libc-dev i2c-tools unzip
sudo raspi-config
```

Enable **Interface Options → I2C** and reboot. SPI is not needed. Kernel GPIO
character-device API v2 is used directly, avoiding libgpiod version differences.
Use an up-to-date OS/kernel with GPIO v2 support (kernel 5.10 or newer).

## 2. Copy and compile

Extract `SafePlace_Pi_v0.1.zip` on Windows. Copy the resulting `safeplace-pi`
folder to your Pi. If your account is `omar` and hostname `safeplace`, run this
from PowerShell in the folder containing `safeplace-pi`:

```powershell
scp -r .\safeplace-pi omar@safeplace.local:/home/omar/
ssh omar@safeplace.local
```

Then on the Pi:

```bash
cd ~/safeplace-pi
make -j2
```

The ZIP contains source, not a prebuilt executable for a different computer.
It needs only the standard C++ library and Linux development headers. It does
not download dependencies or require Python for the application or tests.

## 3. Run simulation in two SSH terminals

Terminal A:

```bash
cd ~/safeplace-pi
./build/safeplace analyze --simulate
```

Terminal B:

```bash
cd ~/safeplace-pi
./build/safeplace sensors --simulate --scenario demo
```

The deterministic demo sequence is approximately:

| Virtual time | Input |
| --- | --- |
| 0–12 s | Normal gas response and stationary sensor |
| 12–44 s | Gas response rises, stays high and falls |
| 50–58 s | Sustained shaking |
| 70–95 s | Tilt increases to 8° and later returns |
| 110–115 s | ADC and acceleration readings stop |
| 120–122 s | Test button press |

Alarms occur after dwell and filter settling, not exactly when input changes.
At the end it stays normal until Ctrl+C. Additional scenarios are `normal`,
`gas`, `shaking`, `tilt`, `fault`, and `combined`.

For faster demonstration:

```bash
./build/safeplace sensors --simulate --scenario demo --speed 10 --duration 200
```

Simulation uses a fixed 100 Hz virtual sampling clock. If the Pi is busy or
storage is slow, playback can fall behind real time instead of skipping synthetic
samples. This does not change hardware acquisition: genuine hardware gaps remain
invalid and still reset tilt settling.

`--duration` for sensors is in virtual seconds; analysis duration, when provided,
is wall-clock seconds. Accelerated timestamps are synthetic and can lie ahead
of the wall clock. All simulation records are labelled and stored separately.
Use speed 1 for the clearest live explanation and reproducible sampling.

View the latest machine-readable status from a third terminal:

```bash
./build/safeplace status --simulate
```

Run automated checks:

```bash
make test
```

The test suite takes roughly one minute. It uses temporary data folders
and separate real processes/message queues. `KEEP_TEST_DATA=1 make test`
preserves failure artifacts for troubleshooting.

## 4. Check real hardware

Stop simulation with Ctrl+C. With power off, connect the verified circuit.
Then boot and run:

```bash
ls /dev/i2c-*
sudo i2cdetect -y 1
```

Expected addresses: `48` and `53`. Scan only when SafePlace is stopped.
Check the normal account is a member of `gpio` and `i2c` using `groups`.
If needed:

```bash
sudo usermod -aG gpio,i2c "$USER"
```

Log out and back in after changing groups. Do not use GPIO while another
program owns the same lines.

Start these in separate terminals:

```bash
./build/safeplace analyze --hardware
```

```bash
./build/safeplace sensors --hardware
```

Press the button: after debounce, LED + buzzer should activate for two seconds
and an `alarm_test` event should be saved. A held button does not repeat until
released. A test does not silence an active hazard. A missing sensor produces
a short fault chirp every five seconds; a hazard is continuous. The drivers are
active-high and assume the transistor and LED connections documented below.

In the normal profile, gas readings are recorded during warm-up, but gas alarms are inhibited until
`mq5_conditioned=true` and the configured per-start warm-up has elapsed. The
status explicitly shows `gas_ready=false` in that state. Tilt requires saved
installation calibration. Shaking detection and the button can operate without
gas conditioning or tilt calibration.

**Sensor health caveat:** `gas_sensor_ok` means valid ADS1115 communication and
an in-range ADC value. It does not verify that the MQ-5 heater is working or
that its AO cable is intact. A disconnected analog wire may float. Check those
electrically; software cannot establish their integrity with this circuit.

## 5. Condition and calibrate

Winsen specifies at least 48 hours initial MQ-5 preheating under its standard
test conditions. Complete the manufacturer's conditioning procedure with the
module safely mounted and powered; its heater gets hot. The 120-second software
warm-up is a configurable per-start demonstration delay, not a substitute for
initial conditioning and not a guarantee of stabilization after a long power-off.

After conditioning, edit `config/safeplace.conf`:

```ini
mq5_conditioned=true
```

Stop the sensor process. In clean air and with the ADXL345 rigidly fixed in its
intended installation reference position:

```bash
./build/safeplace calibrate --hardware --confirm-clean-air
```

The combined `calibrate` command waits the configured warm-up, then collects ten seconds of data. For an independent tilt reference, use `calibrate-tilt --hardware` with the intended config; that command does not require gas conditioning. It rejects
excess motion, unstable gas, implausible gravity and a baseline above the example
clear threshold. If the module's clean-air voltage exceeds that threshold, first
inspect its wiring/readings and choose appropriate demonstrator thresholds;
do not simply assume a higher voltage is safe.

It saves `data/hardware/calibration.txt`: gas baseline and gravity vector. This
is an installation reference, **not ppm calibration or proof of safe air**.
It is never automatically replaced at restart. Recalibrate only deliberately
when the mounting reference is known. Do not reset the reference to hide a tilt.

Restart sensors. Use `status --hardware` and inspect the recordings. All voltage
settings refer to the **divided ADS1115 A0 voltage**, not the original MQ-5 AO.
Actual initial sensitivity/offsets vary. Tune gas thresholds from measured data;
tilt/vibration defaults are for a tabletop model, not a real building.

## 6. Automatic startup — after hardware testing

Run from the project folder. Create the service account only if absent:

```bash
id safeplace
```

If that reports no such user:

```bash
sudo useradd --system --user-group --no-create-home --shell /usr/sbin/nologin safeplace
```

Install the compiled program, edited configuration and service files:

```bash
sudo usermod -aG gpio,i2c safeplace
sudo install -d /opt/safeplace /etc/safeplace
sudo install -d -o safeplace -g safeplace -m 0750 /var/lib/safeplace
sudo install -m 0755 build/safeplace /opt/safeplace/safeplace
sudo install -m 0644 config/safeplace.conf /etc/safeplace/safeplace.conf
sudo sed -i 's|^data_dir=.*|data_dir=/var/lib/safeplace|' /etc/safeplace/safeplace.conf
sudo install -d -o safeplace -g safeplace -m 0750 /var/lib/safeplace/hardware
sudo install -o safeplace -g safeplace -m 0640 data/hardware/calibration.txt /var/lib/safeplace/hardware/calibration.txt
sudo install -m 0644 systemd/safeplace-sensors.service systemd/safeplace-analysis.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now safeplace-analysis safeplace-sensors
```

Stop manual processes before enabling services. The calibration copy command
assumes step 5 succeeded. Never copy simulated calibration into hardware data.
If preserving previous hardware alarm state/history matters, move it deliberately
into the service data folder too; do not have both instances running.

Check:

```bash
systemctl status safeplace-sensors safeplace-analysis
journalctl -u safeplace-sensors -u safeplace-analysis -n 50 --no-pager
ipcs -q
```

After a reboot, both should start without a terminal. Sensor alarms work without
the analysis process, Wi-Fi or internet. Later dashboard/mobile/cloud processes
must never be required for local alarm operation. Systemd restarts crashed
processes, but there is no external hardware watchdog or certified failsafe.
Linux userspace and SD-card IO are not hard real-time.

## Files you will use later

Under `data/simulation` or `data/hardware` (or `/var/lib/safeplace/hardware`):

| File | Contents |
| --- | --- |
| `latest.json` | Latest measurements, alarms, readiness, calibration and storage flags |
| `telemetry-v2-YYYY-MM-DD.csv` | Approximately one saved measurement summary per second |
| `events-YYYY-MM-DD.jsonl` | Durable event start/clear records and system transitions |
| `latest_analysis.json` | Forecasts, validation errors, vibration statistics and stale status |
| `forecasts-YYYY-MM-DD.jsonl` | Analysis snapshots archived every five seconds, including projection target time |
| `calibration.txt` | Explicitly saved installation reference |
| `alarm_state.txt` | Active hazard latches restored after process restart |
| `ipc.key` | Filesystem token used to identify the Linux message queue |

Dates/timestamps use UTC. Display them in Africa/Cairo in the future app.
No automatic log deletion is implemented: monitor SD-card free space and archive
CSV files as history grows. Telemetry is buffered by the OS; the last few readings
can be lost on abrupt power failure. Event lines use `fdatasync`, subject to the
storage device's own guarantees. Atomic latest-file replacement prevents partial
JSON reads; that snapshot alone is not a power-loss-proof database.

## Wiring expected by the program

| Physical Pi pin | BCM / function | Connection |
| --- | --- | --- |
| 1 | 3.3 V | ADS1115 + ADXL345 logic supplies |
| 2 | 5 V | MQ-5 and buzzer supply |
| 3 | GPIO2 / SDA | Both I²C modules' SDA |
| 5 | GPIO3 / SCL | Both I²C modules' SCL |
| 6 | Ground | Shared ground |
| 11 | GPIO17 | LED through 330 Ω |
| 13 | GPIO27 | Buzzer NPN base through 1 kΩ; 10 kΩ base-to-ground |
| 15 | GPIO22 | Normally open button to ground; internal pull-up enabled |

ADXL345 CS → 3.3 V; SDO → ground. ADS1115 ADDR → ground. MQ-5 AO → 10 kΩ →
A0 junction → 10 kΩ → ground. A0 junction also → 100 nF → ground. ADC supply
has its own 100 nF bypass. Buzzer negative → collector; emitter → ground;
buzzer positive → 5 V. Diode stripe → buzzer positive. Verify the actual
transistor's pinout and breakout power labels, not their physical order.

## Troubleshooting

- `Permission denied`: check `gpio`/`i2c` groups and log back in.
- `Inappropriate ioctl` on GPIO: update the OS/kernel; GPIO v2 support is required.
- I²C device ID mismatch: check module/address and ADXL345 CS/SDO wiring.
- `gas_ready=false`: inspect conditioning flag, warm-up and ADC communication.
- `tilt_valid=false`: calibrate and wait for a stationary quiet period. It is
  intentionally invalid during shaking and settling, not zero degrees.
- Active alarm remains during a disconnected sensor: intentional. Missing data
  must not be interpreted as a cleared hazard.
- Forecast unavailable: allow at least ~60–120 seconds of continuous valid data,
  depending on horizon and sampling; motion/fault gaps restart that history.
- No IPC: both processes must use the same config, source mode, Linux user and
  executable build. Inspect `ipcs -q` and the receive counter.
- Duplicate process: stop the old instance. Do not delete a lock file while an
  instance is running; the lock protects hardware ownership.

See `docs/ARCHITECTURE.md`, `docs/FEATURES.md`, and `docs/REQUIREMENTS.md` for the
engineering explanation and what remains before submission.
