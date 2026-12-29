import asyncio
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from backend.app.main import create_app, Runtime
from backend.app.models import Telemetry, Settings
from backend.app.storage import Store
from simulator.source import Simulator, SCENARIOS


@pytest.fixture
def client(tmp_path):
    app = create_app(tmp_path)
    with TestClient(app) as client:
        code = app.state.runtime.pair_code
        token = client.post("/api/pair", json={"code": code}).json()["token"]
        client.headers["Authorization"] = "Bearer " + token
        client.token = token
        yield client


def test_startup_pair_and_api(client):
    assert client.get("/api/health").json()["api_version"] == "1.0"
    assert client.get("/api/live").status_code == 200
    assert client.get("/").status_code == 200
    assert client.post("/api/pair", json={"code": "wrong"}).status_code == 401


def test_authentication(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        assert client.get("/api/settings").status_code == 401


def test_websocket(client):
    with client.websocket_connect("/ws/live") as ws:
        ws.send_json({"token": client.token})
        data = ws.receive_json()
        assert data["api_version"] == "1.0"
        assert data["status"]["mode"] == "simulation"


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_scenario_schema(scenario):
    sim = Simulator()
    sim.scenario = scenario
    item, analysis, events = sim.sample()
    sample = Telemetry.model_validate(item)
    assert sample.source == "simulation"
    if scenario == "sensor_failure":
        assert sample.gas_adc_v is None
    if scenario == "strong_shaking":
        assert sample.alarms.suspected_earthquake and sample.tilt_change_deg is None
    if scenario == "tilt_alarm":
        assert sample.alarms.tilt
    if scenario == "multiple_hazards":
        assert sample.alarms.gas and sample.alarms.suspected_earthquake
    if scenario == "warm_up":
        assert not sample.gas_ready
    if scenario == "missing_calibration":
        assert not sample.calibration_valid
    assert not analysis["gas_adc_v_forecast"]["available"]


def test_clears_and_dedup(tmp_path):
    sim = Simulator()
    sim.scenario = "gas_leak"
    sample, analysis, events = sim.sample()
    db = Store(tmp_path / "history.sqlite3")
    assert db.put("event", events[0])
    assert not db.put("event", events[0])
    sim.scenario = "normal"
    _, _, clears = sim.sample()
    assert clears[0]["state"] == "clear"


def test_persistence_and_sources(tmp_path):
    path = tmp_path / "history.sqlite3"
    sim = Simulator()
    item, _, _ = sim.sample()
    db = Store(path)
    assert db.put("telemetry", item)
    hardware = {**item, "source": "hardware"}
    assert db.put("telemetry", hardware)
    restored = Store(path)
    assert len(restored.query("telemetry", "simulation")) == 1
    assert len(restored.query("telemetry", "hardware")) == 1
    # Same seq after reboot remains a distinct record when timestamp changes.
    item["timestamp"] = "2030-01-01T00:00:00+00:00"
    assert restored.put("telemetry", item)


def test_invalid_and_null():
    item, _, _ = Simulator().sample()
    item["gas_sensor_ok"] = False
    item["gas_adc_v"] = 1.0
    assert Telemetry.model_validate(item).gas_adc_v is None
    item["schema_version"] = 999
    with pytest.raises(ValidationError):
        Telemetry.model_validate(item)
    item["schema_version"] = 1
    item["timestamp"] = "bad"
    with pytest.raises(ValidationError):
        Telemetry.model_validate(item)


def test_ack_and_exports(client):
    rt = client.app.state.runtime
    sim = Simulator()
    sim.scenario = "gas_leak"
    item, analysis, events = sim.sample()
    asyncio.run(rt.ingest(item, analysis, events))
    e = events[0]
    result = client.post(
        "/api/events/" + e["event_id"] + "/acknowledge",
        params={"device_id": e["device_id"], "source": "simulation"},
    )
    assert result.json()["physical_alarm_changed"] is False
    assert any(
        r["acknowledged"]
        for r in client.get("/api/events").json()
        if r["event_id"] == e["event_id"]
    )
    assert (
        client.get("/api/export/telemetry?format=csv")
        .headers["content-type"]
        .startswith("text/csv")
    )
    assert isinstance(client.get("/api/export/events?format=json").json(), list)
    assert client.get("/api/statistics").status_code == 200
    assert client.get("/api/telemetry/history?start=bad").status_code == 422


def test_hardware_no_simulation_fallback(client):
    body = Settings(
        mode="hardware", pi_url="http://127.0.0.1:1", timeout_s=0.2
    ).model_dump()
    assert client.put("/api/settings", json=body).status_code == 200
    assert client.get("/api/telemetry/latest").json() is None
    assert client.get("/api/device").json()["status"]["mode"] == "hardware"


def test_simulator_controls(client):
    assert (
        client.post("/api/simulation", json={"scenario": "gas_leak"}).status_code == 200
    )
    assert (
        client.post("/api/simulation", json={"scenario": "unknown"}).status_code == 422
    )
    assert (
        client.post(
            "/api/simulation", json={"scenario": "normal", "action": "stop"}
        ).json()["running"]
        is False
    )


def test_pi_reader_partial_rotation(tmp_path):
    path = (
        Path(__file__).resolve().parents[2] / "raspberry-pi/network-service/bridge.py"
    )
    spec = importlib.util.spec_from_file_location("bridge", path)
    bridge = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bridge)
    csv = tmp_path / "telemetry-2026-01-01.csv"
    csv.write_text(
        "device_id,source,seq,timestamp,gas_adc_v\npi,hardware,1,2026-01-01T00:00:00Z,NaN\npi,hard",
        encoding="utf-8",
    )
    (tmp_path / "events-2026-01-01.jsonl").write_text(
        '{"event_id":"a"}\n{"broken":', encoding="utf-8"
    )
    result = bridge.Files(tmp_path).snapshot()
    assert result["telemetry"]["gas_adc_v"] is None
    assert len(result["events"]) == 1
    (tmp_path / "telemetry-2026-01-02.csv").write_text(
        "device_id,source,seq,timestamp,gas_adc_v\npi,hardware,2,2026-01-02T00:00:00Z,0.4\n",
        encoding="utf-8",
    )
    assert bridge.Files(tmp_path).snapshot()["telemetry"]["seq"] == 2


def test_unavailable_forecast_and_shaking(tmp_path):
    runtime = Runtime(tmp_path)
    sim = Simulator()
    sim.scenario = "strong_shaking"
    asyncio.run(runtime.ingest(*sim.sample()))
    assert not runtime.analysis["tilt_change_deg_forecast"]["available"]
    assert runtime.latest["tilt_change_deg"] is None


def test_forecast_history(tmp_path):
    runtime = Runtime(tmp_path)
    sim = Simulator()
    for _ in range(6):
        asyncio.run(runtime.ingest(*sim.sample()))
    assert runtime.analysis["gas_adc_v_forecast"]["available"]
    assert len(runtime.db.query("forecast", "simulation")) == 6
