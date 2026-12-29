# Validation record

Software milestone v0.2, 25 November 2026.

## v0.2 additions

The normal conditioning gate is preserved. Core tests check that explicit demo
mode can activate measured-voltage alarms after warm-up while leaving gas readiness
false; a warm-up argument alone cannot bypass the normal config gate. Invalid
readings retain active demo hazards. Tilt-only references and old numeric gas
references round-trip without fabricating a gas baseline. Old 24-column and new
26-column CSV records are both readable. An end-to-end test checks demonstration
labels, events, version-2 IPC and the independent tilt-calibration CLI in simulation.
Physical calibration and prototype alarm thresholds still require verification
on the user's actual assembly.

## Timing regression fix

On the original version, deliberate host-process pauses made 40 of 75 stationary
simulated summaries invalid in a regression run. Simulation timestamps had been
derived from host wall pacing, so scheduling/IO delays became missing synthetic
samples and repeatedly reset tilt settling. Version 0.1.1 advances synthetic time
by exactly 0.01 seconds per sample and uses wall time only for playback pacing.
Hardware still uses measured elapsed time; its missing samples are not fabricated.
An additional test verifies a genuine gap still invalidates tilt and permits
recovery only after fresh samples and quiet settling. Forecast history span is
now populated even when fewer than 30 valid points are available.

## Completed in the development environment

Built with g++ using C++17 and `-Wall -Wextra -Wpedantic`. `make test` passed.
No physical Raspberry Pi or sensors were connected to this environment.

Core checks cover:

- Alarm confirmation/clear dwell and hysteresis.
- Invalid readings interrupt pending transitions and retain active alarms.
- Three-dimensional relative tilt and missing-calibration behavior.
- Sustained shaking and suppression of unreliable tilt during motion.
- Gas readiness inhibition during warm-up/unconditioned operation.
- Restoration of active alarm latches.
- Rolling horizon-matched prediction validation and persistence fallback.
- CSV round-trip, missing readings, malformed rows and JSON string escaping.

End-to-end checks launch real, separate C++ processes and Linux System V queues:

- Simulated gas, suspected-earthquake, tilt, sensor-fault and button events all
  have start and clear transitions.
- Receiver reports nonzero actual IPC message count.
- Analysis reports stale input when the sensor process stops.
- Sensor recording continues without analysis.
- A restarted analysis process replays history without treating old data as live.
- Restarted sensing reconnects, and analysis becomes available after enough data.
- Duplicate sensor process is refused by the ownership lock.
- Both gas and tilt forecasts become available in uninterrupted normal simulation.
- Repeated deliberate host scheduling pauses do not invalidate synthetic stationary tilt.

## Still required on the user's Raspberry Pi

| Check | Status |
| --- | --- |
| GPIO header/transistor/module wiring verified | Pending physical check |
| ADS1115 and ADXL345 detected at 0x48 and 0x53 | Pending |
| ADC voltage agrees with a multimeter | Pending |
| Acceleration axes/magnitude agree with sensor orientation | Pending |
| LED/buzzer/button behavior | Pending |
| MQ-5 initial conditioning and stabilized clean-air recording | Pending |
| Deliberate installation calibration accepted | Pending |
| Thresholds tuned from actual readings | Pending |
| Repeatable shaking/tilt model demonstrations | Pending |
| Sensor disconnect/reconnect behavior and actual sampling timing | Pending |
| Autostart after reboot without opening a terminal | Pending |

Simulation validates software behavior on synthetic inputs, not real-world gas
detection accuracy, earthquake attribution or building safety. No accuracy,
false-alarm rate or field forecast quality is claimed before collecting and
evaluating real measurements.
