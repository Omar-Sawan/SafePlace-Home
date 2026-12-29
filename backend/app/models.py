import math
from datetime import datetime, timezone
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def utc():
    return datetime.now(timezone.utc).isoformat()


def timestamp(value):
    result = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("Timestamp requires a timezone")
    return result.astimezone(timezone.utc).isoformat()


class Alarms(BaseModel):
    gas: bool | None = None
    suspected_earthquake: bool | None = None
    tilt: bool | None = None


class Telemetry(BaseModel):
    model_config = ConfigDict(extra="allow", allow_inf_nan=False)
    schema_version: Literal[1, "1", "1.0"] = 1
    device_id: str = Field(min_length=1, max_length=100)
    source: Literal["hardware", "simulation"]
    seq: int = Field(ge=0)
    timestamp: str
    uptime_s: float | None = Field(default=None, ge=0)
    gas_adc_v: float | None = None
    gas_response_delta_v: float | None = None
    gas_type: str = "Unknown"
    gas_ppm: float | None = None
    acceleration_g: dict[str, float | None] = Field(default_factory=dict)
    vibration_rms_g: float | None = None
    vibration_peak_g: float | None = None
    tilt_change_deg: float | None = None
    gas_sensor_ok: bool | None = None
    accelerometer_ok: bool | None = None
    gas_ready: bool | None = None
    tilt_valid: bool | None = None
    alarms: Alarms = Field(default_factory=Alarms)
    test_active: bool | None = None
    calibration_valid: bool | None = None
    mq5_conditioned: bool | None = None
    storage_ok: bool | None = None
    outputs_active: bool | None = None

    @field_validator("timestamp")
    @classmethod
    def valid_timestamp(cls, value):
        return timestamp(value)

    @model_validator(mode="after")
    def validity(self):
        if self.gas_sensor_ok is not True:
            self.gas_adc_v = self.gas_response_delta_v = self.gas_ppm = None
        if self.accelerometer_ok is not True:
            self.acceleration_g = {"x": None, "y": None, "z": None}
            self.vibration_rms_g = self.vibration_peak_g = None
        if self.tilt_valid is not True or self.alarms.suspected_earthquake:
            self.tilt_change_deg = None
        return self


class Event(BaseModel):
    model_config = ConfigDict(extra="allow", allow_inf_nan=False)
    event_id: str = Field(min_length=1, max_length=180)
    device_id: str
    timestamp: str
    source: Literal["hardware", "simulation"]
    type: str
    state: str
    value: float | None = None
    detail: str = ""
    origin: Literal["embedded", "backend", "simulator"] = "embedded"
    confirmed_earthquake: bool = False
    severity: Literal["info", "warning", "critical"] = "info"

    @field_validator("timestamp")
    @classmethod
    def valid_timestamp(cls, value):
        return timestamp(value)

    @model_validator(mode="after")
    def event_severity(self):
        if self.state in ("start", "active"):
            self.severity = (
                "critical"
                if self.type
                in ("gas_detected", "suspected_earthquake", "tilt_threshold_exceeded")
                else "warning"
            )
        return self


class Settings(BaseModel):
    edge_node: str = Field(default='',max_length=40)
    mode: Literal["hardware", "simulation"] = "simulation"
    pi_url: str = "http://raspberrypi.local:8081"
    pi_token: str = ""
    interval_s: float = Field(default=1, ge=0.2, le=60)
    timeout_s: float = Field(default=3, ge=0.2, le=30)
    reconnect_s: float = Field(default=2, ge=0.2, le=60)
    stale_s: float = Field(default=5, ge=2, le=300)
    retention_days: int = Field(default=30, ge=1, le=3650)

    @field_validator("pi_url")
    @classmethod
    def url(cls, value):
        from urllib.parse import urlparse

        parsed = urlparse(value)
        if (
            parsed.scheme not in ("http", "https")
            or not parsed.hostname
            or parsed.username
        ):
            raise ValueError("Use an HTTP(S) host URL without credentials")
        return value.rstrip("/")


class ScenarioRequest(BaseModel):
    scenario: str
    action: Literal["start", "stop", "reset"] = "start"


class PairRequest(BaseModel):
    code: str = Field(min_length=1, max_length=100)


class HelpRequest(BaseModel):
    """A request logged by the local server, never an external emergency call."""
    request_id: str = Field(min_length=8, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")
    event_id: str = Field(min_length=1, max_length=180)
    device_id: str = Field(min_length=1, max_length=100)
    source: Literal["hardware", "simulation"]
    message: str = Field(min_length=1, max_length=500)

    @field_validator("message")
    @classmethod
    def nonblank_message(cls, value):
        if not value.strip():
            raise ValueError("Enter a help request message")
        return value.strip()


def clean(value):
    """Normalize file NaN/Infinity to unavailable values before schema validation."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, list):
        return [clean(v) for v in value]
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    return value
