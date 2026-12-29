import asyncio
import csv
import hashlib
import hmac
import io
import json
import logging
import os
import secrets
import socket
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import httpx
from fastapi import (
    Depends,
    FastAPI,
    HTTPException,
    Query,
    Request,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from .models import (
    Telemetry,
    Event,
    Settings,
    ScenarioRequest,
    PairRequest,
    HelpRequest,
    clean,
    utc,
    timestamp,
)
from .storage import Store
from simulator.source import Simulator, SCENARIOS

ROOT = Path(__file__).resolve().parents[2]
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("safeplace")


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class Runtime:
    def __init__(self, root):
        self.root = root
        self.db = Store(root / "data" / "safeplace.sqlite3")
        config = root / "config" / "settings.json"
        defaults = json.loads(config.read_text()) if config.exists() else {}
        self.settings = Settings(**(self.db.settings() or defaults))
        self.sim = Simulator()
        prior_simulation = self.db.query("telemetry", "simulation", limit=1)
        if prior_simulation:
            previous = prior_simulation[0]
            self.sim.previous = {
                **{
                    key: bool(value)
                    for key, value in previous.get("alarms", {}).items()
                },
                "sensor_fault": previous.get("gas_sensor_ok") is False,
                "calibration_required": previous.get("calibration_valid") is False,
                "physical_alarm_test": previous.get("test_active") is True,
            }
        self.latest = None
        self.analysis = None
        self.connected = False
        self.last_success = None
        self.error = None
        self.revision = 0
        self.lock = asyncio.Lock()
        self.pair_code = (
            os.environ.get("SAFEPLACE_PAIR_CODE") or secrets.token_hex(4).upper()
        )
        self.pi_cursor = None
        self.history_cursor = None
        self.pruned_at = 0
        self.pair_attempts = {}

    def status(self):
        age = None
        if self.latest:
            age = max(
                0,
                time.time()
                - datetime.fromisoformat(self.latest["timestamp"]).timestamp(),
            )
        alarms = self.latest.get("alarms", {}) if self.latest else {}
        stale = age is None or age > self.settings.stale_s
        invalid = (
            any(v is None for v in alarms.values())
            or not self.latest
            or not all(
                self.latest.get(k) is True
                for k in (
                    "gas_sensor_ok",
                    "accelerometer_ok",
                    "gas_ready",
                    "calibration_valid",
                    "tilt_valid",
                )
            )
        )
        state = (
            "alarm"
            if any(alarms.values())
            else (
                "unavailable"
                if not self.connected or stale
                else ("warning" if invalid else "normal")
            )
        )
        analysis_age = (
            max(
                0,
                time.time()
                - datetime.fromisoformat(self.analysis["generated_at"]).timestamp(),
            )
            if self.analysis
            else None
        )
        return dict(
            connected=self.connected,
            stale=stale,
            telemetry_age_s=age,
            overall=state,
            analysis_age_s=analysis_age,
            last_success=self.last_success,
            error=self.error,
            mode=self.settings.mode,
            scenario=self.sim.scenario,
            simulation_running=self.sim.running,
            configured_pi_url=self.settings.pi_url,
        )

    async def snapshot(self):
        async with self.lock:
            history = await asyncio.to_thread(
                self.db.query, "telemetry", self.settings.mode, limit=120
            )
            events = await asyncio.to_thread(
                self.db.query, "event", self.settings.mode, limit=100
            )
            status = self.status()
            analysis = self.analysis
            if analysis and (
                status["stale"]
                or not status["connected"]
                or status["analysis_age_s"] > self.settings.stale_s
            ):
                analysis = {
                    **analysis,
                    **{
                        key: {
                            "available": False,
                            "reason": "Telemetry unavailable or stale",
                        }
                        for key in ("gas_adc_v_forecast", "tilt_change_deg_forecast")
                    },
                }
            return dict(
                api_version="1.0",
                telemetry=self.latest,
                analysis=analysis,
                status=status,
                history=history[::-1],
                events=events,
                server_time=utc(),
                help_requests=await asyncio.to_thread(self.db.help_requests, self.settings.mode),
            )

    async def connection(self, connected):
        if connected == self.connected:
            return
        self.connected = connected
        stamp = utc()
        event = dict(
            event_id=str(uuid.uuid4()),
            device_id="laptop-link",
            source=self.settings.mode,
            timestamp=stamp,
            type="device_reconnected" if connected else "device_disconnected",
            state="clear" if connected else "start",
            origin="backend",
            detail="Laptop source connection",
            confirmed_earthquake=False,
        )
        await asyncio.to_thread(self.db.put, "event", event)

    async def ingest(self, sample, analysis, events):
        if sample:
            valid = Telemetry.model_validate(clean(sample)).model_dump()
            if valid["source"] != self.settings.mode:
                raise ValueError("Source mode mismatch")
            await asyncio.to_thread(self.db.put, "telemetry", valid)
            if self.latest is None or valid["timestamp"] >= self.latest["timestamp"]:
                self.latest = valid
        if analysis:
            try:
                analysis = clean(analysis.copy())
                analysis.pop("earthquake_probability", None)
                analysis.pop("collapse_probability", None)
                analysis["generated_at"] = timestamp(analysis["generated_at"])
                analysis.update(
                    source=self.settings.mode,
                    device_id=(self.latest or {}).get("device_id", "unknown"),
                )
                if (
                    not self.latest
                    or self.latest.get("tilt_valid") is not True
                    or self.latest["alarms"]["suspected_earthquake"]
                ):
                    analysis["tilt_change_deg_forecast"] = {
                        "available": False,
                        "reason": "Motion or invalid tilt measurement",
                    }
                if analysis.get("source_stale"):
                    for key in ("gas_adc_v_forecast", "tilt_change_deg_forecast"):
                        analysis[key] = {
                            "available": False,
                            "reason": "Source telemetry is stale",
                        }
                self.analysis = analysis
                await asyncio.to_thread(self.db.put, "forecast", analysis)
            except (KeyError, TypeError, ValueError, AttributeError):
                self.analysis = None
                log.warning("Analysis output is malformed; valid telemetry is retained")
        for item in events:
            try:
                event = Event.model_validate(clean(item)).model_dump()
                if event["source"] == self.settings.mode:
                    await asyncio.to_thread(self.db.put, "event", event)
            except (ValueError, ValidationError):
                log.warning("Rejected invalid event")
        self.last_success = utc()

    async def run(self):
        async with httpx.AsyncClient(trust_env=False) as client:
            while True:
                try:
                    async with self.lock:
                        if self.settings.mode == "simulation":
                            if self.sim.running and self.sim.scenario != "disconnect":
                                await self.ingest(*self.sim.sample())
                                await self.connection(True)
                            else:
                                await self.connection(False)
                        elif self.settings.edge_node:
                            nodes=self.edge.nodes() if hasattr(self,'edge') else []
                            node=next((n for n in nodes if n['node_id']==self.settings.edge_node and n['online']),None)
                            if node and node.get('legacy'):
                                await self.ingest(node['legacy'],None,[])
                                await self.connection(True)
                            else:
                                await self.connection(False)
                        else:
                            url = self.settings.pi_url + "/api/snapshot"
                            response = await client.get(
                                url,
                                params={
                                    "cursor": self.pi_cursor or "",
                                    "history_cursor": self.history_cursor or "",
                                },
                                headers={
                                    "Authorization": "Bearer " + self.settings.pi_token
                                },
                                timeout=self.settings.timeout_s,
                            )
                            response.raise_for_status()
                            body = response.json()
                            await self.ingest(
                                body.get("telemetry"),
                                body.get("analysis"),
                                body.get("events", []),
                            )
                            for sample in body.get("history", []):
                                try:
                                    valid = Telemetry.model_validate(
                                        clean(sample)
                                    ).model_dump()
                                    if valid["source"] == "hardware":
                                        await asyncio.to_thread(
                                            self.db.put, "telemetry", valid
                                        )
                                except (ValueError, ValidationError):
                                    log.warning("Skipped invalid historical telemetry")
                            self.pi_cursor = body.get("cursor")
                            self.history_cursor = body.get("history_cursor")
                            await self.connection(True)
                        self.error = None
                        stale = self.status()["stale"]
                        if getattr(self, "was_stale", False) != stale:
                            await asyncio.to_thread(
                                self.db.put,
                                "event",
                                dict(
                                    event_id=str(uuid.uuid4()),
                                    device_id="laptop-link",
                                    source=self.settings.mode,
                                    timestamp=utc(),
                                    type="stale_telemetry",
                                    state="start" if stale else "clear",
                                    origin="backend",
                                    detail="Telemetry freshness changed",
                                ),
                            )
                            self.was_stale = stale
                        if time.monotonic() - self.pruned_at > 3600:
                            await asyncio.to_thread(
                                self.db.cleanup, self.settings.retention_days
                            )
                            self.pruned_at = time.monotonic()
                        self.revision += 1
                except asyncio.CancelledError:
                    raise
                except Exception as error:
                    self.error = (
                        f"{type(error).__name__}: source unavailable or invalid"
                    )
                    log.warning(self.error)
                    await self.connection(False)
                    self.revision += 1
                await asyncio.sleep(
                    self.settings.interval_s
                    if self.connected
                    else self.settings.reconnect_s
                )


def create_app(root=None):
    runtime = Runtime(
        Path(root) if root else Path(os.environ.get("SAFEPLACE_ROOT", ROOT))
    )

    from .home_routes import attach_home
    home_scheduler = None

    @asynccontextmanager
    async def lifespan(app):
        print(
            "Pairing code (enter in laptop browser or mobile app): "
            + runtime.pair_code,
            flush=True,
        )
        print(
            "Laptop URL: http://localhost:" + os.environ.get("SAFEPLACE_PORT", "8000"),
            flush=True,
        )
        try:
            for ip in sorted(set(socket.gethostbyname_ex(socket.gethostname())[2])):
                print(
                    "LAN URL: http://"
                    + ip
                    + ":"
                    + os.environ.get("SAFEPLACE_PORT", "8000"),
                    flush=True,
                )
        except OSError:
            pass
        task = asyncio.create_task(runtime.run())
        home_task = asyncio.create_task(home_scheduler())
        yield
        home_task.cancel()
        try:
            await home_task
        except asyncio.CancelledError:
            pass
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    app = FastAPI(title="SafePlace API", version="1.0", lifespan=lifespan)
    app.state.runtime = runtime

    def authorized(token):
        if not token or len(token) > 200:
            return False
        with runtime.db.connect() as db:
            return bool(
                db.execute(
                    "SELECT 1 FROM clients WHERE token_hash=?", (digest(token),)
                ).fetchone()
            )

    def auth(request: Request):
        value = request.headers.get("Authorization", "")
        if not value.startswith("Bearer ") or not authorized(value[7:]):
            raise HTTPException(
                401, "Pair this client using the code shown in the host terminal"
            )

        return digest(value[7:])

    home_scheduler = attach_home(app, runtime, auth)

    @app.get("/api/health")
    def health():
        return {"api_version": "1.0", "service": "SafePlace", "home_version":"2.0.0", "ok": True}

    @app.post("/api/pair")
    def pair(body: PairRequest, request: Request):
        host = request.client.host
        attempts = [
            t for t in runtime.pair_attempts.get(host, []) if time.monotonic() - t < 60
        ]
        if len(attempts) >= 10:
            raise HTTPException(429, "Wait one minute before trying again")
        runtime.pair_attempts[host] = attempts + [time.monotonic()]
        if not hmac.compare_digest(body.code.upper(), runtime.pair_code.upper()):
            raise HTTPException(401, "Incorrect pairing code")
        token = secrets.token_urlsafe(32)
        with runtime.db.connect() as db:
            db.execute("INSERT INTO clients VALUES(?)", (digest(token),))
        return {"token": token, "api_version": "1.0"}

    @app.get("/api/device", dependencies=[Depends(auth)])
    async def device():
        return {
            "telemetry": runtime.latest,
            "status": runtime.status(),
            "analysis": runtime.analysis,
        }

    @app.get("/api/live", dependencies=[Depends(auth)])
    async def live():
        return await runtime.snapshot()

    @app.get(
        "/api/telemetry/latest",
        dependencies=[Depends(auth)],
        response_model=Telemetry | None,
    )
    def latest():
        return runtime.latest

    @app.get("/api/analysis/latest", dependencies=[Depends(auth)])
    async def analysis():
        return (await runtime.snapshot())["analysis"]

    @app.get("/api/network", dependencies=[Depends(auth)])
    def network(request: Request):
        port = request.url.port or 8000
        try:
            addresses = sorted(set(socket.gethostbyname_ex(socket.gethostname())[2]))
        except OSError:
            addresses = []
        return {
            "urls": [
                f"http://{ip}:{port}" for ip in addresses if not ip.startswith("127.")
            ],
            "note": "Choose the laptop Wi-Fi or hotspot address reachable from your phone.",
        }

    def query(kind, source, start, end, limit, offset):
        return runtime.db.query(
            kind,
            source or runtime.settings.mode,
            timestamp(start) if start else None,
            timestamp(end) if end else None,
            limit,
            offset,
        )

    @app.get(
        "/api/telemetry/history",
        dependencies=[Depends(auth)],
        response_model=list[Telemetry],
    )
    def history(
        source: str | None = None,
        start: str | None = None,
        end: str | None = None,
        limit: int = Query(1000, ge=1, le=10000),
        offset: int = Query(0, ge=0),
    ):
        try:
            return query("telemetry", source, start, end, limit, offset)
        except ValueError:
            raise HTTPException(422, "Use ISO 8601 timestamps with timezone")

    @app.get("/api/forecasts/history", dependencies=[Depends(auth)])
    def forecasts(
        source: str | None = None,
        start: str | None = None,
        end: str | None = None,
        limit: int = Query(1000, ge=1, le=10000),
        offset: int = Query(0, ge=0),
    ):
        try:
            return query("forecast", source, start, end, limit, offset)
        except ValueError:
            raise HTTPException(422, "Use ISO timestamps with timezone")

    @app.get("/api/events", dependencies=[Depends(auth)])
    def events(
        source: str | None = None,
        start: str | None = None,
        end: str | None = None,
        limit: int = Query(1000, ge=1, le=10000),
        offset: int = Query(0, ge=0),
    ):
        try:
            return query("event", source, start, end, limit, offset)
        except ValueError:
            raise HTTPException(422, "Use ISO timestamps with timezone")

    @app.get("/api/events/active", dependencies=[Depends(auth)])
    def active_events():
        rows = runtime.db.query("event", runtime.settings.mode, limit=10000)
        latest = {}
        groups = {
            "device_reconnected": "device_disconnected",
            "sensor_recovery": "sensor_fault",
        }
        for row in rows:
            latest.setdefault(
                (row["device_id"], groups.get(row["type"], row["type"])), row
            )
        return [r for r in latest.values() if r["state"] in ("start", "active")]

    @app.post("/api/events/{event_id}/acknowledge", dependencies=[Depends(auth)])
    def acknowledge(event_id: str, device_id: str, source: str):
        if not runtime.db.acknowledge(source, device_id, event_id, utc()):
            raise HTTPException(404, "Event not found")
        runtime.revision += 1
        return {"acknowledged": True, "physical_alarm_changed": False}

    @app.get("/api/settings", dependencies=[Depends(auth)])
    def settings():
        return {**runtime.settings.model_dump(), "pi_token": ""}

    @app.get("/api/mobile/alerts", dependencies=[Depends(auth)])
    def mobile_alerts(since: str, limit: int = Query(100, ge=1, le=500)):
        try:
            since = timestamp(since)
        except ValueError:
            raise HTTPException(422, "Use a timestamp with timezone")
        return runtime.db.mobile_alerts(runtime.settings.mode, since, limit)

    @app.post("/api/help-requests", dependencies=[Depends(auth)])
    def request_help(body: HelpRequest):
        try:
            result = runtime.db.help_request(body.model_dump(), utc())
        except LookupError:
            raise HTTPException(404, "Event not found")
        except ValueError as error:
            raise HTTPException(409, str(error))
        runtime.revision += 1
        return {**result, "external_emergency_service_contacted": False}

    @app.get("/api/help-requests", dependencies=[Depends(auth)])
    def help_requests(source: str | None = None, limit: int = Query(100, ge=1, le=500)):
        return runtime.db.help_requests(source or runtime.settings.mode, limit)

    @app.put("/api/settings", dependencies=[Depends(auth)])
    async def save_settings(body: Settings):
        async with runtime.lock:
            changed = (
                body.mode != runtime.settings.mode
                or body.pi_url != runtime.settings.pi_url
            )
            if not body.pi_token:
                body.pi_token = runtime.settings.pi_token
            await asyncio.to_thread(runtime.db.settings, body.model_dump())
            runtime.settings = body
            if changed:
                runtime.latest = runtime.analysis = None
                runtime.pi_cursor = None
                runtime.history_cursor = None
                runtime.connected = False
            runtime.revision += 1
        return {"saved": True}

    @app.post("/api/connection/test", dependencies=[Depends(auth)])
    async def test_connection():
        async with httpx.AsyncClient(trust_env=False) as client:
            try:
                r = await client.get(
                    runtime.settings.pi_url + "/api/snapshot",
                    headers={"Authorization": "Bearer " + runtime.settings.pi_token},
                    timeout=runtime.settings.timeout_s,
                )
                r.raise_for_status()
                return {
                    "ok": True,
                    "telemetry_available": bool(r.json().get("telemetry")),
                }
            except Exception:
                return {
                    "ok": False,
                    "detail": "Check Pi address, bridge token, port and network",
                }

    @app.get("/api/simulation", dependencies=[Depends(auth)])
    def simulation():
        return {
            "scenarios": SCENARIOS,
            "scenario": runtime.sim.scenario,
            "running": runtime.sim.running,
        }

    @app.post("/api/simulation", dependencies=[Depends(auth)])
    async def control(body: ScenarioRequest):
        if runtime.settings.mode != "simulation":
            raise HTTPException(409, "Select simulation mode first")
        if body.scenario not in SCENARIOS:
            raise HTTPException(422, "Unknown scenario")
        async with runtime.lock:
            if body.action == "reset":
                runtime.sim.scenario = "normal"
                runtime.sim.step = 0
            else:
                runtime.sim.scenario = body.scenario
            runtime.sim.running = body.action != "stop"
            runtime.sim.step = 0
        return simulation()

    @app.get("/api/statistics", dependencies=[Depends(auth)])
    def statistics(
        source: str | None = None, start: str | None = None, end: str | None = None
    ):
        try:
            samples = query("telemetry", source, start, end, 10000, 0)
            rows = query("event", source, start, end, 10000, 0)[::-1]
        except ValueError:
            raise HTTPException(422, "Invalid date range")
        result = {"sample_count": len(samples), "query_cap": 10000}
        for key in (
            "gas_adc_v",
            "gas_response_delta_v",
            "vibration_rms_g",
            "vibration_peak_g",
            "tilt_change_deg",
        ):
            values = [s[key] for s in samples if s.get(key) is not None]
            result[key] = {
                "minimum": min(values) if values else None,
                "maximum": max(values) if values else None,
                "average": sum(values) / len(values) if values else None,
                "valid_samples": len(values),
            }
        starts = {}
        durations = []
        gas_starts = []
        for event in rows:
            key = (event["device_id"], event["type"])
            if event["state"] in ("start", "active"):
                starts.setdefault(key, event["timestamp"])
                if event["type"] == "gas_detected":
                    gas_starts.append(event["timestamp"])
            elif event["state"] in ("clear", "end", "resolved") and key in starts:
                duration = (
                    datetime.fromisoformat(event["timestamp"])
                    - datetime.fromisoformat(starts.pop(key))
                ).total_seconds()
                if event["type"] == "gas_detected":
                    durations.append(max(0, duration))
        result["gas_events"] = {
            "count": len(gas_starts),
            "completed_durations_s": durations,
            "average_duration_s": (
                sum(durations) / len(durations) if durations else None
            ),
            "ongoing_duration_s": max(
                [
                    (
                        datetime.now(timezone.utc) - datetime.fromisoformat(v)
                    ).total_seconds()
                    for k, v in starts.items()
                    if k[1] == "gas_detected"
                ],
                default=None,
            ),
            "recurring_hours_utc": (
                {
                    str(h): sum(datetime.fromisoformat(t).hour == h for t in gas_starts)
                    for h in range(24)
                }
                if len(gas_starts) >= 5
                else None
            ),
        }
        result["availability"] = {
            k: (
                sum(s.get(k) is True for s in samples) / len(samples)
                if samples
                else None
            )
            for k in ("gas_sensor_ok", "accelerometer_ok", "tilt_valid")
        }
        result["event_count"] = len(rows)
        return result

    @app.get("/api/export/{kind}", dependencies=[Depends(auth)])
    def export(
        kind: str,
        format: str = "csv",
        source: str | None = None,
        start: str | None = None,
        end: str | None = None,
        limit: int = Query(10000, ge=1, le=10000),
        offset: int = Query(0, ge=0),
    ):
        if kind not in ("telemetry", "events"):
            raise HTTPException(404, "Unknown export")
        try:
            rows = query(
                "event" if kind == "events" else kind, source, start, end, limit, offset
            )
        except ValueError:
            raise HTTPException(422, "Invalid date")
        if format == "json":
            return Response(
                json.dumps(rows),
                media_type="application/json",
                headers={"Content-Disposition": f'attachment; filename="{kind}.json"'},
            )
        if format != "csv":
            raise HTTPException(422, "Choose csv or json")
        out = io.StringIO()
        fields = (
            sorted(set().union(*(r.keys() for r in rows))) if rows else ["timestamp"]
        )
        writer = csv.DictWriter(out, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    k: json.dumps(v) if isinstance(v, (dict, list)) else v
                    for k, v in row.items()
                }
            )
        return Response(
            out.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{kind}.csv"'},
        )

    @app.websocket("/ws/live")
    async def websocket(ws: WebSocket):
        origin = ws.headers.get("origin")
        if origin and origin.split("://")[-1] != ws.headers.get("host"):
            await ws.close(code=1008)
            return
        await ws.accept()
        try:
            credentials = await asyncio.wait_for(ws.receive_json(), timeout=10)
            if not authorized(credentials.get("token", "")):
                await ws.close(code=1008)
                return
            revision = -1
            while True:
                if runtime.revision != revision:
                    await asyncio.wait_for(
                        ws.send_json(await runtime.snapshot()), timeout=5
                    )
                    revision = runtime.revision
                try:
                    message = await asyncio.wait_for(ws.receive_text(), timeout=0.4)
                    if message == "ping":
                        await ws.send_json({"type": "pong"})
                except asyncio.TimeoutError:
                    pass
        except (WebSocketDisconnect, asyncio.TimeoutError, RuntimeError, ValueError):
            pass

    dist = ROOT / "dashboard" / "dist"
    if dist.exists():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/")
        def index():
            return FileResponse(dist / "index.html")

    return app


app = create_app()
