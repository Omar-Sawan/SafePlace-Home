# Feature decisions and measurement limits

## Gas alarm and history — implemented

The ADS1115 reads MQ-5 AO after the equal-resistor voltage divider. The software
uses A0-to-ground, a ±4.096 V measurement range and a 125 µV/count conversion.
This does **not** permit inputs above its actual 3.3 V supply. Original AO is
approximately twice the recorded voltage when the resistors are equal.

Example alarm: A0 at or above 1.50 V continuously for two seconds. Clear: at or
below 1.20 V continuously for five seconds. These are prototype defaults, not
gas concentration or lower explosive limit thresholds. They require adjustment
after hardware measurements. Warm-up/conditioning flags inhibit gas alarms and
explicitly mark readings not ready. Sensor communication faults are separate.

Event type `gas_detected` has `started` and `cleared` transitions. Missing readings
never clear an already active alarm. The stored raw measurement, installation
baseline delta, timestamps and event history support persistence analysis and
time-of-day analysis later. Multi-day recurrence learning is not implemented yet.

MQ-5 responds to several combustible gases. A single scalar response, with
unknown concentration and environmental effects, cannot uniquely distinguish
methane from propane or butane. This implementation reports `gas_type=unknown`
and `gas_ppm=null`. It does not call the reading AQI, CO, CO₂ or general air
quality. A multi-gas classifier would need appropriate additional sensors,
controlled labelled calibration data and validation, not just an AI label.

## Explicit uncalibrated demo profile (v0.2)

`config/demo.conf` enables a labelled voltage-threshold demonstration after
startup warm-up without setting the conditioning flag or claiming gas readiness.
It uses a separate data directory and 0.50/0.20 V demonstration thresholds, with
2/5 second confirmation/clearing dwell. These are not safety limits. See
`PHYSICAL_DEMO.md`. The independent `calibrate-tilt` command does not depend
on gas conditioning and does not fabricate a missing gas baseline.

## Gas projections — implemented, provisional

The analysis process uses up to 120 seconds of contiguous, ready readings.
It compares linear trend extrapolation with holding the last reading unchanged
(persistence), using rolling historical predictions at the actual requested
horizon. Linear trend is used only if its validation MAE improves by more than
5% over persistence. Otherwise persistence is returned. Until there are enough
valid held-out comparisons, `available=false`.

Default horizon is 30 seconds; the configuration accepts 1–60 seconds. This is a
projection of sensor voltage, not an estimate of gas concentration or a guarantee
of future conditions. Abrupt leaks and changing conditions can defeat it. Alarm
decisions always use actual measurements, never a forecast. Predictions and
their target times are archived every five wall-clock seconds.

## Shaking alarm — implemented; earthquake origin unconfirmed

The ADXL345 is configured for 100 Hz, full resolution, ±2g. The application
polls data-ready and reads three axes from Linux userspace. Sampling is approximate;
there is no interrupt timestamping, FIFO acquisition or calibrated seismometer.
Large shocks can clip the selected ±2g range.

A low-pass gravity estimate (time constant one second) is subtracted from raw
acceleration. The vector residual's RMS and peak over approximately one second
are measured. A sufficiently populated window is required. Sustained RMS above
0.06 g for 1.5 seconds triggers `suspected_earthquake`; RMS at or below 0.03 g
for three seconds clears it. Both LED and buzzer operate. These defaults are
for a tabletop demonstration, not official seismic intensity thresholds.

A desk bump, machinery, walking or handling the sensor can also generate local
shaking. Events explicitly record `confirmed_earthquake=false`. A validated
classifier, installation-specific tests or a trusted external seismic source
would be needed to improve the attribution. No Richter magnitude is reported.

## Vibration history — implemented; earthquake risk forecasting omitted

Measurements include one-second RMS and peak, plus the median RMS and maximum
RMS over the last 60 seconds of available summaries. These describe local
vibration activity. They are **not** median earthquake magnitude, a regional
hazard model, or probability of a future earthquake. A quiet sensor does not mean
the region has low earthquake risk. There is no earthquake probability forecast.

## Tilt monitoring and projection — implemented, with a saved reference

The sensor must be rigidly mounted to the object being monitored. A loose
breadboard measures breadboard movement. Explicit calibration captures the
installation gravity vector. Relative tilt is the angle between the low-pass
gravity vector and that saved reference, using the full three-dimensional vector
angle, so the calculation does not require one particular mounting orientation.

During motion, gravity and dynamic acceleration cannot be cleanly distinguished
with a lone accelerometer. Tilt becomes unavailable when RMS is too large or
acceleration norm is inconsistent with quiet gravity. After motion stops, it
requires a quiet settling period before becoming valid again. Invalid tilt is
recorded as null and does not clear an already active tilt alarm.

Example threshold: relative change at least 5° for three seconds; clear at most
3° for five seconds. These are deliberately visible model-demonstration values,
not a civil engineering safety assessment. Once enough valid stationary history
exists, the same validated trend/persistence comparison produces a short tilt
projection. It does not forecast failure time or collapse probability.

Building collapse can occur without measurable overall tilt, and tilt can occur
without imminent collapse. Real structural assessment would need an engineer,
appropriate mounting, calibrated instrumentation, structural information and
often multiple sensing locations. This prototype reports **tilt change requiring
inspection**, never “building safe” or “collapse predicted.”

## Additional implemented product features

- Physical TEST button exercises the LED and buzzer and logs a separate test event.
- Multiple hazards remain independently active; one cleared condition cannot
  silence another active condition.
- Invalid data, warm-up, missing calibration and stale analysis remain distinct
  from normal observations.
- Alarm latches are saved and restored across process restarts when the state
  file is available. They are not reset just because a sensor disconnects.
- Sensor/control and analysis are separate C++ processes with real Linux
  System V message-queue IPC. Neither internet nor analysis is required for
  local alarm operation.
- Simulation never opens hardware devices and has a separate data directory.
- Systemd service files support boot startup and restart after process failure.

## Suggested next improvements, after real measurements

1. Add an hourly gas-event count and event duration summary after collecting
   useful continuous history. First inspect raw sensor drift and readiness.
2. If a temperature/humidity module is already available, use it to record
   environmental context for MQ-5 response changes. Do not claim compensation
   without calibration data. Ask which modules are available before buying more.
3. A physical model with a rigid sensor mount makes tilt and shaking demonstrations
   repeatable. It adds more immediate value than another uncalibrated sensor.
4. Add a labelled replay dataset and compare any proposed anomaly model against
   the current baseline before claiming the assignment's AI bonus. Current
   least-squares/persistence forecasting is not presented as an AI implementation.

## Primary technical references

- Winsen MQ-5: https://www.winsen-sensor.com/product/mq-5.html
- TI ADS1115 datasheet: https://www.ti.com/lit/ds/symlink/ads1115.pdf
- ADXL345 datasheet: https://www.analog.com/media/en/technical-documentation/data-sheets/ADXL345.pdf
- Analog Devices inclination sensing: https://www.analog.com/en/resources/app-notes/an-1057.html
- USGS earthquake prediction: https://www.usgs.gov/faqs/can-you-predict-earthquakes
- Linux GPIO character API: https://www.kernel.org/doc/html/latest/userspace-api/gpio/chardev.html

These references describe devices/methods. They do not validate this particular
assembled prototype; that requires tests on the actual hardware.
