# v0.2 physical demonstration guide

This profile demonstrates voltage-threshold alarms and installation-relative
tilt on the actual hardware. It does not establish gas concentration, a safe
atmosphere or structural safety. No dashboard/mobile app is created.

## Update an existing installation

Stop both SafePlace programs with Ctrl+C. Download the updated package and
extract it on the laptop. From Windows PowerShell in the directory containing
the extracted `safeplace-pi` folder, copy the source and the new demonstration
configuration (substitute the Pi's current address if it has changed):

```powershell
scp -r .\safeplace-pi\src pi@192.168.137.126:~/safeplace-pi/
scp .\safeplace-pi\config\demo.conf pi@192.168.137.126:~/safeplace-pi/config/
```

The existing normal configuration, recorded data and calibration are preserved.
Copy the included tests, Makefile and docs as well if you want to run the updated
test suite on the Pi; they are not needed to compile or use the new functions.
In the Pi terminal:

```bash
cd ~/safeplace-pi
make -j2
```

Restart both programs from this same new executable: the local IPC frame version
changed. An old receiver cannot decode the new frame. Historical 24-column CSV
rows remain readable; wider rows go into new `telemetry-v2-YYYY-MM-DD.csv` files.

## Install the tilt reference independently

Reconnect the buzzer only with power unplugged. Mount it separately from the
accelerometer to prevent feedback. Rigidly mount the ADXL345 to the model/product
whose tilt you want to demonstrate. Put the model in the intended reference
position, keep it stationary, and leave the sensor program stopped.

```bash
./build/safeplace calibrate-tilt --hardware --config config/demo.conf
```

This collects ten seconds of acceleration. It rejects excessive noise, missing
samples and gravity outside its plausibility window. It does not require gas
conditioning, change the conditioning flag, or calibrate gas. It preserves an
existing gas baseline if present; otherwise it saves `tilt-only` rather than
fabricating a baseline. The reference is saved under `demo-data/hardware`.

## Run the complete prototype

Terminal A:

```bash
./build/safeplace analyze --hardware --config config/demo.conf
```

Terminal B:

```bash
./build/safeplace sensors --hardware --config config/demo.conf
```

Stop with Ctrl+C. This runs indefinitely; no test expires while you are handling
the product. The startup line must show `software=v0.2` and
`gas_mode=uncalibrated-demo`. Both programs must use the demonstration config.

1. Leave the assembly stationary and check `tilt_valid=true` after settling.
2. Press and release the button once: LED and buzzer should activate for two
   seconds. The button does not silence other active alarms.
3. Slowly tilt the model by roughly 8–10 degrees and hold it still. During motion
   tilt is intentionally unavailable. Allow approximately 6–10 seconds after
   movement stops for gravity filtering, quiet settling and confirmation. A
   valid angle above 5 degrees for three seconds triggers the tilt alarm.
4. Return it to the saved reference and hold still. A valid angle at or below
   3 degrees for five seconds clears the tilt alarm. Another active hazard can
   keep the shared LED/buzzer on.

## Explicit gas-response demonstration settings

The new `config/demo.conf` keeps:

```ini
mq5_conditioned=false
gas_demo_mode=true
gas_warmup_s=120
gas_high_v=0.50
gas_clear_v=0.20
gas_confirm_s=2
gas_clear_s=5
```

These thresholds refer to voltage at ADS1115 A0 after the divider. They were
chosen to lie between the user's reported clean-air readings and observed
exposure peak; they are educational demonstration values, not validated gas
concentration/flammability limits. A short peak may not satisfy the two-second
confirmation; do not extend an uncontrolled fuel release to force an alarm.

For the first 120 seconds, `gas_alarm_enabled=false`. After warm-up, valid ADC
data enables demonstration decisions. Status continues to report
`mq5_conditioned=false` and `gas_ready=false`; it additionally reports:

```json
{
  "gas_demo_mode": true,
  "gas_alarm_enabled": true,
  "gas_measurement_quality": "uncalibrated_demo"
}
```

A measured voltage at or above 0.50 V for two seconds activates the demonstration
alarm. At or below 0.20 V for five seconds clears it. Faults and missing data
cannot be used to clear an active alarm. All events retain the demonstration
flag. A provisional raw-voltage trend can be calculated, but ppm, gas type and
earthquake/collapse probabilities remain unknown.

Verify the alarm path electrically or with an appropriate manufacturer-compatible
controlled test-gas setup. Do not vent lighter fuel around powered breadboards;
this mode is not a gas-exposure procedure. Do not interpret absent alarms as
proof of safe air. Complete initial conditioning and properly controlled sensor
characterization before making detection-performance claims.

The normal `config/safeplace.conf` leaves demo mode off. Its gas decisions remain
gated by actual conditioning and startup warm-up. Do not mark conditioning
complete to enable an unconditioned demonstration. Demo and normal data directories
are separate, so the demonstration reference and event history do not overwrite
the normal installation's records.

## Inspect status and events

```bash
./build/safeplace status --hardware --config config/demo.conf
```

```bash
grep -E '"type":"(gas_detected|suspected_earthquake|tilt_threshold_exceeded|alarm_test)"' demo-data/hardware/events-*.jsonl
```

Settings can be reviewed with:

```bash
grep -E '^(mq5_conditioned|gas_demo_mode|gas_warmup_s|gas_high_v|gas_clear_v)=' config/demo.conf
```
