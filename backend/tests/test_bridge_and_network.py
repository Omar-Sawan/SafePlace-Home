import asyncio
import importlib.util
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from fastapi.testclient import TestClient
from backend.app.main import create_app
from backend.app.models import Settings
from simulator.source import Simulator


def bridge_module():
    file = (
        Path(__file__).resolve().parents[2] / "raspberry-pi/network-service/bridge.py"
    )
    spec = importlib.util.spec_from_file_location("bridge", file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_history_cursor_large_file_and_append(tmp_path):
    path = tmp_path / "telemetry-2026-01-01.csv"
    header = "device_id,source,seq,timestamp\n"
    lines = [f"pi,hardware,{i},2026-01-01T00:00:00Z\n" for i in range(1205)]
    path.write_text(header + "".join(lines))
    reader = bridge_module().Files(tmp_path)
    first, cursor = reader.history_page()
    assert len(first) == 1000
    second, cursor = reader.history_page(cursor)
    assert len(second) == 205
    with path.open("a") as stream:
        stream.write("pi,hardware,1205,2026-01-01T00:00:01Z\n")
        stream.write("pi,hardware,1206,unfinished")
    more, cursor = reader.history_page(cursor)
    assert [r["seq"] for r in more] == [1205]
    with path.open("a") as stream:
        stream.write("\n")
    # A complete malformed timestamp is read but will be rejected by the backend model.
    assert len(reader.history_page(cursor)[0]) == 1


def test_history_truncation_resynchronizes(tmp_path):
    path = tmp_path / "telemetry-2026-01-01.csv"
    path.write_text("seq,timestamp\n1,2026-01-01T00:00:00Z\n2,2026-01-01T00:00:01Z\n")
    reader = bridge_module().Files(tmp_path)
    _, cursor = reader.history_page()
    path.write_text("seq,timestamp\n0,2026-01-02T00:00:00Z\n")
    assert reader.history_page(cursor)[0][0]["seq"] == 0


def test_hardware_link_disconnect_reconnect(tmp_path):
    item, analysis, events = Simulator().sample()
    item = {**item, "source": "hardware", "device_id": "test-fixture"}
    payload = {"telemetry": item, "analysis": analysis, "events": [], "history": [item]}
    available = [True]

    class Pi(BaseHTTPRequestHandler):
        def do_GET(self):
            if not available[0]:
                self.send_error(503)
                return
            data = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    pi = ThreadingHTTPServer(("127.0.0.1", 0), Pi)
    threading.Thread(target=pi.serve_forever, daemon=True).start()
    app = create_app(tmp_path)
    app.state.runtime.settings = Settings(
        mode="hardware",
        pi_url=f"http://127.0.0.1:{pi.server_port}",
        interval_s=0.2,
        reconnect_s=0.2,
        timeout_s=0.2,
        pi_token="fixture-token",
    )

    def await_state(expected):
        for _ in range(80):
            if app.state.runtime.connected is expected:
                return
            time.sleep(0.05)
        raise AssertionError("Connection state transition timed out")

    try:
        with TestClient(app):
            await_state(True)
            available[0] = False
            await_state(False)
            available[0] = True
            await_state(True)
            rows = app.state.runtime.db.query("telemetry", "hardware")
            assert len(rows) == 1
            assert not app.state.runtime.db.query("telemetry", "simulation")
            kinds = {r["type"] for r in app.state.runtime.db.query("event", "hardware")}
            assert {"device_reconnected", "device_disconnected"} <= kinds
    finally:
        pi.shutdown()
        pi.server_close()


def test_stale_forecasts_are_masked(tmp_path):
    app = create_app(tmp_path)
    runtime = app.state.runtime
    sim = Simulator()
    for _ in range(6):
        asyncio.run(runtime.ingest(*sim.sample()))
    runtime.connected = False
    snapshot = asyncio.run(runtime.snapshot())
    assert snapshot["analysis"]["gas_adc_v_forecast"]["available"] is False
    assert runtime.analysis["gas_adc_v_forecast"]["available"] is True


def test_missing_alarm_state_cannot_be_normal(tmp_path):
    app = create_app(tmp_path)
    sample, analysis, events = Simulator().sample()
    sample.pop("alarms")
    asyncio.run(app.state.runtime.ingest(sample, analysis, events))
    app.state.runtime.connected = True
    assert app.state.runtime.status()["overall"] == "warning"


def test_malformed_analysis_retains_valid_sensor_input(tmp_path):
    app = create_app(tmp_path)
    sample, _, events = Simulator().sample()
    asyncio.run(app.state.runtime.ingest(sample, {"generated_at": "invalid"}, events))
    assert app.state.runtime.latest["gas_adc_v"] is not None
    assert app.state.runtime.analysis is None


def test_simulation_restart_emits_clear_for_previous_alarm(tmp_path):
    app = create_app(tmp_path)
    simulator = Simulator()
    simulator.scenario = "gas_leak"
    asyncio.run(app.state.runtime.ingest(*simulator.sample()))
    restarted = create_app(tmp_path)
    _, _, events = restarted.state.runtime.sim.sample()
    assert any(
        event["type"] == "gas_detected" and event["state"] == "clear"
        for event in events
    )
