"""Deterministic laptop demonstrations. No GPIO or network control of the Pi."""

import math
import statistics
from collections import deque
from datetime import datetime, timedelta, timezone

SCENARIOS = [
    "normal",
    "gas_leak",
    "persistent_gas",
    "strong_shaking",
    "gradual_tilt",
    "tilt_alarm",
    "multiple_hazards",
    "sensor_failure",
    "warm_up",
    "missing_calibration",
    "alarm_test",
    "stale",
    "disconnect",
    "recovery",
]


class Simulator:
    def __init__(self):
        self.scenario = "normal"
        self.running = True
        self.seq = 0
        self.step = 0
        self.previous = {}
        self.started = datetime.now(timezone.utc)
        self.pending = deque(maxlen=1000)
        self.vibration_window = deque(maxlen=1000)
        self.window_started = self.started
        self.errors = {"gas_adc_v": [], "tilt_change_deg": []}

    def sample(self):
        self.seq += 1
        self.step += 1
        s = self.scenario
        gas = s in ("gas_leak", "persistent_gas", "multiple_hazards")
        shake = s in ("strong_shaking", "multiple_hazards")
        tilt = s in ("tilt_alarm", "multiple_hazards")
        gas_ok = s != "sensor_failure"
        ready = s != "warm_up"
        calibration = s != "missing_calibration"
        angle = (
            8.0 if tilt else (min(self.step * 0.08, 9) if s == "gradual_tilt" else 0.3)
        )
        tilt = tilt or angle >= 5
        valid = calibration and not shake
        now = datetime.now(timezone.utc)
        if self.step == 1:
            self.window_started = now
        stamp = (now - timedelta(seconds=60) if s == "stale" else now).isoformat()
        gas_v = 1.4 if gas else round(0.42 + 0.01 * math.sin(self.seq / 6), 4)
        item = dict(
            schema_version=1,
            device_id="safeplace-demo",
            source="simulation",
            seq=self.seq,
            timestamp=stamp,
            epoch_s=now.timestamp(),
            uptime_s=(now - self.started).total_seconds(),
            gas_adc_v=gas_v if gas_ok else None,
            gas_response_delta_v=round(gas_v - 0.42, 4) if gas_ok else None,
            gas_type="Unknown",
            gas_ppm=None,
            gas_threshold_delta_v=0.35,
            acceleration_g={
                "x": 0.25 * math.sin(self.seq) if shake else 0.005,
                "y": 0.22 * math.cos(self.seq) if shake else 0.003,
                "z": 1.18 if shake else 1.0,
            },
            vibration_rms_g=0.24 if shake else 0.006,
            vibration_peak_g=0.48 if shake else 0.012,
            tilt_change_deg=angle if valid else None,
            tilt_threshold_deg=5.0,
            gas_sensor_ok=gas_ok,
            accelerometer_ok=True,
            gas_ready=ready,
            tilt_valid=valid,
            alarms={
                "gas": gas and ready and gas_ok,
                "suspected_earthquake": shake,
                "tilt": tilt and valid,
            },
            test_active=s == "alarm_test",
            calibration_valid=calibration,
            mq5_conditioned=ready,
            storage_ok=True,
            outputs_active=gas or shake or (tilt and valid) or s == "alarm_test",
        )
        flags = {
            **item["alarms"],
            "sensor_fault": not gas_ok,
            "calibration_required": not calibration,
            "physical_alarm_test": item["test_active"],
        }
        events = []
        for name, active in flags.items():
            if active != self.previous.get(name, False):
                kind = {"gas": "gas_detected", "tilt": "tilt_threshold_exceeded"}.get(
                    name, name
                )
                events.append(
                    dict(
                        event_id=f"demo:{self.started.isoformat()}:{self.seq}:{kind}",
                        device_id=item["device_id"],
                        timestamp=now.isoformat(),
                        epoch_s=now.timestamp(),
                        source="simulation",
                        type=kind,
                        state="start" if active else "clear",
                        detail="Deterministic demonstration scenario: " + s,
                        origin="simulator",
                        value={
                            "gas": item["gas_adc_v"],
                            "tilt": item["tilt_change_deg"],
                            "suspected_earthquake": item["vibration_rms_g"],
                        }.get(name),
                        confirmed_earthquake=False,
                    )
                )
        self.previous = flags
        for target, predictions in list(self.pending):
            if now.timestamp() >= target:
                for key, predicted in predictions.items():
                    actual = item.get(key)
                    if (
                        actual is not None
                        and predicted is not None
                        and s != "stale"
                        and now.timestamp() - target <= 2
                    ):
                        self.errors[key].append(abs(actual - predicted))
                        self.errors[key] = self.errors[key][-600:]
                self.pending.remove((target, predictions))

        def forecast(value, available, key):
            errors = self.errors[key]
            mae = sum(errors) / len(errors) if errors else None
            return dict(
                available=available,
                reason=(
                    None if available else "Insufficient data or invalid measurement"
                ),
                current=value,
                projected=value if available else None,
                method="persistence" if available else None,
                slope_per_minute=0.0 if available else None,
                valid_samples=(
                    self.step
                    if value is not None
                    and s != "stale"
                    and (key != "gas_adc_v" or ready)
                    else 0
                ),
                span_s=max(0, (now - self.window_started).total_seconds()),
                validation_mae=mae,
                persistence_mae=mae,
            )

        self.vibration_window.append(
            (now.timestamp(), item["vibration_rms_g"], item["vibration_peak_g"])
        )
        recent = [
            row for row in self.vibration_window if now.timestamp() - row[0] <= 60
        ]
        analysis = dict(
            generated_at=now.isoformat(),
            last_sample_at=stamp,
            source_stale=s == "stale",
            projection_target_at=(now + timedelta(seconds=30)).isoformat(),
            horizon_s=30,
            ipc_messages_received=None,
            gas_adc_v_forecast=forecast(
                item["gas_adc_v"],
                self.step >= 5 and gas_ok and ready and s != "stale",
                "gas_adc_v",
            ),
            tilt_change_deg_forecast=forecast(
                item["tilt_change_deg"],
                self.step >= 5 and valid and s != "stale",
                "tilt_change_deg",
            ),
            vibration_last_60s={
                "median_g": statistics.median(row[1] for row in recent),
                "maximum_g": max(row[2] for row in recent),
            },
            simulation_analysis=True,
        )
        self.pending.append(
            (
                now.timestamp() + 30,
                {
                    "gas_adc_v": analysis["gas_adc_v_forecast"]["projected"],
                    "tilt_change_deg": analysis["tilt_change_deg_forecast"][
                        "projected"
                    ],
                },
            )
        )
        return item, analysis, events
