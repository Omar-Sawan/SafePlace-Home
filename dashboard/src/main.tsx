import React, { useEffect, useRef, useState } from "react";

import { createRoot } from "react-dom/client";

import {

  AreaChart,

  Area,

  LineChart,

  Line,

  CartesianGrid,

  XAxis,

  YAxis,

  Tooltip,

  ResponsiveContainer,

  Legend,

} from "recharts";

import {

  ShieldCheck,

  LayoutDashboard,

  Flame,

  Activity,

  Building2,

  ChartNoAxesCombined,

  Bell,

  History,

  Cpu,

  Settings,

  Wifi,

  Moon,

  Sun,

  Download,

  Check,

  TriangleAlert,

  Menu,

} from "lucide-react";

import "./style.css";
import {HomeAssistant} from "./HomeAssistant";
import {ExtrasPanel} from "./ExtrasPanel";



type Row = Record<string, any>;

const pages = [
  "Home Assistant", "Devices", "Schedules", "Command history",

  "Overview",

  "Gas Monitoring",

  "Earthquake and Vibration",

  "Structural Tilt",

  "Forecasting and Analytics",

  "Alerts and Events",

  "Historical Data",

  "Device Health",

  "Extras test",

  "Settings",

];

const icons = [
  ShieldCheck, Building2, History, Check,

  LayoutDashboard,

  Flame,

  Activity,

  Building2,

  ChartNoAxesCombined,

  Bell,

  History,

  Cpu,

  Activity,

  Settings,

];

const time = (v: any) => (v ? new Date(v).toLocaleTimeString() : "Unavailable");

const value = (v: any, unit = "", digits = 3) =>

  typeof v === "number" && Number.isFinite(v)

    ? v.toFixed(digits) + (unit ? " " + unit : "")

    : "Unavailable";

const yes = (v: any) =>

  v === true ? "Ready" : v === false ? "Requires attention" : "Unknown";

const label = (v: string) => v.replaceAll("_", " ");

function forecast(a: Row | null, key: string) {

  return a?.[key] || { available: false, reason: "Insufficient data" };

}

let token = localStorage.getItem("safeplace-token") || "";

async function api(path: string, body?: any, method?: string, signal?: AbortSignal) {

  const r = await fetch("/api/" + path, {
    signal,

    method: method || (body ? "POST" : "GET"),

    headers: {

      Authorization: "Bearer " + token,

      "Content-Type": "application/json",

    },

    body: body ? JSON.stringify(body) : undefined,

  });

  if (!r.ok) throw Error((await r.json()).detail || "Request failed");

  return r.json();

}

function Chart({

  rows,

  keys,

  unit,

  title,

  analysis,

}: {

  rows: Row[];

  keys: string[];

  unit: string;

  title: string;

  analysis?: Row | null;

}) {

  const colors = ["#61dfb2", "#8d9bff", "#f5b966", "#fb7591"];

  let data: Row[] = rows.map((r) => ({

    ...r,

    _time: Date.parse(r.timestamp),

    clock: time(r.timestamp),

    x: r.acceleration_g?.x,

    y: r.acceleration_g?.y,

    z: r.acceleration_g?.z,

  }));

  const f =

    analysis && keys.length === 1

      ? forecast(analysis, keys[0] + "_forecast")

      : null;

  if (

    f?.available &&

    f.projected != null &&

    analysis?.projection_target_at &&

    data.length

  ) {

    data = data.map((r, i) => ({

      ...r,

      forecast: i === data.length - 1 ? r[keys[0]] : null,

    }));

    data.push({

      _time: Date.parse(analysis.projection_target_at),

      clock: time(analysis.projection_target_at),

      forecast: f.projected,

    } as any);

  }

  return (

    <section className="card chart">

      <div className="card-head">

        <h3>{title}</h3>

        <span>{unit}</span>

      </div>

      {!rows.length ? (

        <p className="empty">Waiting for measurements</p>

      ) : (

        <ResponsiveContainer width="100%" height={215}>

          <LineChart data={data}>

            <CartesianGrid stroke="var(--grid)" vertical={false} />

            <XAxis

              dataKey="_time"

              type="number"

              domain={["dataMin", "dataMax"]}

              tickFormatter={(v) => time(v)}

              minTickGap={60}

              tick={{ fill: "var(--muted)", fontSize: 12 }}

            />

            <YAxis tick={{ fill: "var(--muted)", fontSize: 12 }} width={45} />

            <Tooltip

              contentStyle={{

                background: "var(--panel)",

                border: "1px solid var(--border)",

                borderRadius: 8,

              }}

            />

            <Legend />

            <>

              {keys.map((key, i) => (

                <Line

                  key={key}

                  name={key.replaceAll("_", " ")}

                  type="linear"

                  dataKey={key}

                  stroke={colors[i]}

                  dot={false}

                  strokeWidth={2}

                  isAnimationActive={false}

                  connectNulls={false}

                />

              ))}

              {f?.available && (

                <Line

                  name="Forecast"

                  dataKey="forecast"

                  stroke="#86a4ff"

                  strokeDasharray="6 4"

                  dot={false}

                  isAnimationActive={false}

                />

              )}

            </>

          </LineChart>

        </ResponsiveContainer>

      )}

    </section>

  );

}

function Metric({

  name,

  val,

  note,

  status = "info",

}: {

  name: string;

  val: string;

  note: string;

  status?: string;

}) {

  return (

    <section className={"card metric " + status}>

      <div className="eyebrow">{name}</div>

      <strong>{val}</strong>

      <span>{note}</span>

    </section>

  );

}

function Forecast({ name, f, unit }: { name: string; f: Row; unit: string }) {

  return (

    <section className="card">

      <div className="card-head">

        <h3>{name} projection</h3>

        <span className="pill info">

          {f.available ? f.method : "Unavailable"}

        </span>

      </div>

      <strong className="projection">

        {f.available ? value(f.projected, unit) : "Insufficient data"}

      </strong>

      {!f.available && <p>{f.reason || "Insufficient valid history"}</p>}

      <dl>

        {[

          ["Current", value(f.current, unit)],

          ["Slope / minute", value(f.slope_per_minute, unit)],

          [

            "Trend",

            typeof f.slope_per_minute === "number"

              ? f.slope_per_minute > 0

                ? "Rising"

                : f.slope_per_minute < 0

                  ? "Falling"

                  : "Stable"

              : "Unavailable",

          ],

          ["Valid samples", f.valid_samples ?? "Unavailable"],

          ["History span", value(f.span_s, "s", 0)],

          ["Validation MAE", value(f.validation_mae, unit)],

          ["Persistence MAE", value(f.persistence_mae, unit)],

        ].map(([k, v]) => (

          <React.Fragment key={k}>

            <dt>{k}</dt>

            <dd>{v}</dd>

          </React.Fragment>

        ))}

      </dl>

    </section>

  );

}

function App() {

  const historyRequest = useRef(0);

  const [paired, setPaired] = useState(!!token),

    [code, setCode] = useState(""),

    [error, setError] = useState(""),

    [page, setPage] = useState("Home Assistant"),

    [live, setLive] = useState<Row>({ history: [], events: [], status: {} }),

    [link, setLink] = useState(false),

    [settings, setSettings] = useState<Row | null>(null),

    [sim, setSim] = useState<Row>({ scenarios: [] }),

    [scenario, setScenario] = useState("normal"),

    [light, setLight] = useState(

      localStorage.getItem("safeplace-theme") === "light",

    ),

    [query, setQuery] = useState(""),

    [eventFilter, setEventFilter] = useState("all"),

    [detail, setDetail] = useState<Row | null>(null),

    [range, setRange] = useState("300"),

    [start, setStart] = useState(""),

    [end, setEnd] = useState(""),

    [past, setPast] = useState<Row[]>([]),

    [stats, setStats] = useState<Row>({}),

    [forecasts, setForecasts] = useState<Row[]>([]),

    [menu, setMenu] = useState(false),

    [message, setMessage] = useState(""),

    [network, setNetwork] = useState<Row>({ urls: [] }),

    [activeEvents, setActiveEvents] = useState<Row[]>([]),

    [historicEvents, setHistoricEvents] = useState<Row[]>([]),

    [sort, setSort] = useState("newest");

  useEffect(() => {

    document.documentElement.dataset.theme = light ? "light" : "dark";

    localStorage.setItem("safeplace-theme", light ? "light" : "dark");

  }, [light]);

  useEffect(() => {

    if (!paired) return;

    let ws: WebSocket,

      retry: ReturnType<typeof setTimeout>,

      ping: ReturnType<typeof setInterval>,

      closed = false;

    const connect = () => {

      ws = new WebSocket(location.origin.replace(/^http/, "ws") + "/ws/live");

      ws.onopen = () => {

        ws.send(JSON.stringify({ token }));

        ping = setInterval(() => {

          if (ws.readyState === 1) ws.send("ping");

        }, 15000);

      };

      ws.onmessage = (e) => {

        const data = JSON.parse(e.data);

        if (data.api_version) {

          setLive(data);

          setLink(true);

        }

      };

      ws.onclose = () => {

        setLink(false);

        clearInterval(ping);

        if (!closed) retry = setTimeout(connect, 2000);

      };

      ws.onerror = () => ws.close();

    };

    connect();

    Promise.all([api("settings"), api("simulation"), api("network")])

      .then(([s, m, n]) => {

        setSettings(s);

        setSim(m);

        setScenario(m.scenario);

        setNetwork(n);

      })

      .catch((e) => setError(e.message));

    return () => {

      closed = true;

      clearTimeout(retry);

      clearInterval(ping);

      ws?.close();

    };

  }, [paired]);

  function params() {

    const p = new URLSearchParams({

      limit: "10000",

      source: live.status?.mode || "simulation",

    });

    if (range === "custom") {

      if (start) p.set("start", new Date(start).toISOString());

      if (end) p.set("end", new Date(end).toISOString());

    } else

      p.set("start", new Date(Date.now() - Number(range) * 1000).toISOString());

    return p.toString();

  }

  async function loadHistory() {

    const requestId = ++historyRequest.current;

    try {

      const p = params();

      const [rows, s, f, e, active] = await Promise.all([

        api("telemetry/history?" + p),

        api("statistics?" + p),

        api("forecasts/history?" + p),

        api("events?" + p),

        api("events/active"),

      ]);

      if (requestId !== historyRequest.current) return;

      setPast(rows.reverse());

      setStats(s);

      setForecasts(f);

      setHistoricEvents(e);

      setActiveEvents(active);

    } catch (e) {

      setError(String(e));

    }

  }

  useEffect(() => {

    if (

      paired &&

      [

        "Historical Data",

        "Forecasting and Analytics",

        "Alerts and Events",

      ].includes(page)

    )

      void loadHistory();

  }, [page, range, paired, live.events?.[0]?.event_id, live.status?.mode]);

  async function run(action: string) {

    try {

      const result = await api("simulation", { scenario, action });

      setSim(result);

      setScenario(result.scenario);

    } catch (e) {

      setError(String(e));

    }

  }

  async function download(kind: string, format: string) {

    try {

      const r = await fetch(

        "/api/export/" + kind + "?format=" + format + "&" + params(),

        { headers: { Authorization: "Bearer " + token } },

      );

      if (!r.ok) throw Error("Export failed");

      const url = URL.createObjectURL(await r.blob());

      const a = document.createElement("a");

      a.href = url;

      a.download = kind + "." + format;

      a.click();

      URL.revokeObjectURL(url);

    } catch (e) {

      setError(String(e));

    }

  }

  const t = live.telemetry || {},

    a = live.analysis,

    s = live.status || {},

    alarms = t.alarms || {},

    history = live.history || [],

    events = live.events || [];

  const current = link && s.connected && !s.stale;

  const state = current ? s.overall : "unavailable";

  const gasForecast = forecast(a, "gas_adc_v_forecast"),

    tiltForecast = forecast(a, "tilt_change_deg_forecast");

  const eventRows = eventFilter === "active" ? activeEvents : historicEvents;

  const filtered = eventRows

    .filter(

      (e: Row) =>

        JSON.stringify(e).toLowerCase().includes(query.toLowerCase()) &&

        (eventFilter === "all" ||

          (eventFilter === "acknowledged"

            ? e.acknowledged

            : eventFilter === "active"

              ? ["start", "active"].includes(e.state)

              : ["clear", "end", "resolved"].includes(e.state))),

    )

    .sort(

      (a: Row, b: Row) =>

        (sort === "newest" ? -1 : 1) *

        (Date.parse(a.timestamp) - Date.parse(b.timestamp)),

    );

  function eventTable(rows: Row[]) {

    return (

      <div className="table-wrap">

        <table>

          <thead>

            <tr>

              <th>Event</th>

              <th>State / severity</th>

              <th>Time</th>

              <th>Source</th>

              <th>Acknowledgment</th>

            </tr>

          </thead>

          <tbody>

            {rows.map((e: Row) => (

              <tr key={e.device_id + e.event_id}>

                <td>

                  <button className="textbutton" onClick={() => setDetail(e)}>

                    {label(e.type)}

                  </button>

                  <small>{e.detail}</small>

                </td>

                <td>

                  <span

                    className={

                      "pill " +

                      (["start", "active"].includes(e.state)

                        ? "warning"

                        : "normal")

                    }

                  >

                    {e.state}

                  </span>

                  <small>{e.severity || "info"}</small>

                </td>

                <td>{new Date(e.timestamp).toLocaleString()}</td>

                <td>

                  {e.source}

                  <small>{e.origin}</small>

                </td>

                <td>

                  <button

                    disabled={e.acknowledged}

                    onClick={() =>

                      api(

                        "events/" +

                          encodeURIComponent(e.event_id) +

                          "/acknowledge?" +

                          new URLSearchParams({

                            device_id: e.device_id,

                            source: e.source,

                          }),

                        {},

                      )

                        .then(() => loadHistory())

                        .catch((e) => setError(e.message))

                    }

                  >

                    {e.acknowledged ? "Acknowledged" : "Acknowledge"}

                  </button>

                </td>

              </tr>

            ))}

          </tbody>

        </table>

        {!rows.length && <p className="empty">No events in this view.</p>}

      </div>

    );

  }

  const filters = (

    <div className="toolbar">

      <select

        aria-label="History range"

        value={range}

        onChange={(e) => setRange(e.target.value)}

      >

        {[

          ["60", "Last minute"],

          ["300", "Last 5 minutes"],

          ["900", "Last 15 minutes"],

          ["3600", "Last hour"],

          ["86400", "Last 24 hours"],

          ["custom", "Custom range"],

        ].map(([v, n]) => (

          <option key={v} value={v}>

            {n}

          </option>

        ))}

      </select>

      {range === "custom" && (

        <>

          <input

            aria-label="Start date"

            type="datetime-local"

            value={start}

            onChange={(e) => setStart(e.target.value)}

          />

          <input

            aria-label="End date"

            type="datetime-local"

            value={end}

            onChange={(e) => setEnd(e.target.value)}

          />

        </>

      )}

      <button onClick={loadHistory}>Load history</button>

    </div>

  );

  const gasCards = (

    <div className="metrics">

      <Metric

        name="MQ-5 sensor response"

        val={value(t.gas_adc_v, "V")}

        note="Gas type unknown · concentration unavailable"

        status={

          current && t.gas_sensor_ok && alarms.gas != null

            ? alarms.gas

              ? "alarm"

              : t.gas_ready

                ? "normal"

                : "warning"

            : "unavailable"

        }

      />

      <Metric

        name="Baseline response delta"

        val={value(t.gas_response_delta_v, "V")}

        note={"Detection threshold " + value(t.gas_threshold_delta_v, "V")}

      />

      <Metric

        name="Sensor readiness"

        val={yes(t.gas_ready)}

        note={"Conditioning " + yes(t.mq5_conditioned)}

        status={current && t.gas_ready ? "normal" : "warning"}

      />

    </div>

  );

  const tiltVisual = (

    <section className="card tilt">

      <div

        className="inclinometer"

        style={{

          transform:

            "rotate(" +

            (current && t.tilt_change_deg != null ? t.tilt_change_deg : 0) +

            "deg)",

        }}

      >

        <Building2 size={100} />

      </div>

      <div>

        <h3>Installation reference</h3>

        <strong>{value(t.tilt_change_deg, "°")}</strong>

        <p>

          {t.tilt_valid

            ? "Measured tilt from the saved reference"

            : "Tilt unavailable. Motion or calibration makes estimation unreliable."}

        </p>

        <span className="pill info">

          Threshold {value(t.tilt_threshold_deg, "°")}

        </span>

      </div>

    </section>

  );

  if (!paired)

    return (

      <div className="pair">

        <div className="card">

          <ShieldCheck size={44} />

          <h1>Connect to SafePlace</h1>

          <p>Enter the pairing code shown in the laptop server terminal.</p>

          <form

            onSubmit={async (e) => {

              e.preventDefault();

              try {

                const r = await api("pair", { code });

                token = r.token;

                localStorage.setItem("safeplace-token", token);

                setPaired(true);

              } catch (e) {

                setError(String(e));

              }

            }}

          >

            <label>

              Pairing code

              <input

                value={code}

                onChange={(e) => setCode(e.target.value)}

                autoComplete="off"

                required

              />

            </label>

            <button className="primary">Connect locally</button>

          </form>

          {error && <p role="alert">{error}</p>}

        </div>

      </div>

    );

  return (

    <div className="shell">

      <aside className={menu ? "open" : ""}>

        <div className="brand">

          <ShieldCheck />

          <b>SafePlace</b>

        </div>

        <span className="nav-label">MONITORING WORKSPACE</span>

        <nav>

          {pages.map((p, i) => {

            const Icon = icons[i];

            return (

              <button

                key={p}

                className={page === p ? "selected" : ""}

                onClick={() => {

                  setPage(p);

                  setMenu(false);

                }}

              >

                <Icon size={19} />

                {p}

              </button>

            );

          })}

        </nav>

        <div className="side-footer">

          <Wifi size={18} />

          <span>

            Local network

            <br />

            <small>Private monitoring system</small>

          </span>

        </div>

      </aside>

      <div className="workspace">

        <header>

          <button

            className="menu"

            aria-label="Toggle navigation"

            onClick={() => setMenu(!menu)}

          >

            <Menu />

          </button>

          <span>{page}</span>

          <div className="header-right">

            <span

              className={

                "pill " + (s.mode === "simulation" ? "simulation" : "info")

              }

            >

              {s.mode === "simulation" ? "SIMULATION MODE" : "HARDWARE MODE"}

            </span>

            <span

              className={"connection " + (current ? "normal" : "unavailable")}

            >

              {link ? "Live connection" : "Reconnecting"}

            </span>

            <button aria-label="Toggle theme" onClick={() => setLight(!light)}>

              {light ? <Moon size={18} /> : <Sun size={18} />}

            </button>

          </div>

        </header>

        <main>

          <div className="page-title">

            <div>

              <p className="eyebrow">

                SAFEPLACE /{" "}

                {s.mode === "simulation" ? "DEMONSTRATION" : "RASPBERRY PI"}

              </p>

              <h1>

                {page === "Overview" ? "Your environment, in view." : page}

              </h1>

            </div>

            <div>

              <small>Last telemetry</small>

              <p>{time(t.timestamp)}</p>

            </div>

          </div>

          {error && (

            <div role="alert" className="banner alarm">

              {error}

              <button onClick={() => setError("")}>Dismiss</button>

            </div>

          )}

          {!current && (

            <div className="banner unavailable">

              Measurements unavailable or stale.{" "}

              {s.error || "Waiting for current telemetry."} Last received values

              are shown with their timestamp.

            </div>

          )}

          {alarms.suspected_earthquake && (

            <div className="banner alarm">

              <TriangleAlert /> Strong shaking detected — suspected earthquake.

              The origin of the shaking is unconfirmed.

            </div>

          )}

          {["Home Assistant","Devices","Schedules","Command history"].includes(page) && <HomeAssistant key="home-controls" page={page} api={api}/>}
          {page === "Extras test" && <ExtrasPanel api={api}/>}
          {page === "Overview" && (

            <>

              <div className={"status-banner " + state}>

                <ShieldCheck />

                <div>

                  <b>

                    {state === "normal"

                      ? "Monitoring normally"

                      : state === "alarm"

                        ? "Active hazard detected"

                        : state === "warning"

                          ? "Monitoring needs attention"

                          : "Monitoring unavailable"}

                  </b>

                  <small>

                    {Object.values(alarms).filter(Boolean).length} active

                    hazards · telemetry age {value(s.telemetry_age_s, "s", 1)}

                  </small>

                </div>

                <span>

                  Physical outputs{" "}

                  {t.outputs_active === true

                    ? "active"

                    : t.outputs_active === false

                      ? "inactive"

                      : "unknown"}

                </span>

              </div>

              <div className="metrics">

                <Metric

                  name="Gas sensor response"

                  val={value(t.gas_adc_v, "V")}

                  note={

                    "MQ-5 / ADS1115 · " +

                    (t.gas_ready ? "Ready" : "Conditioning or unavailable")

                  }

                  status={

                    current && t.gas_sensor_ok && alarms.gas != null

                      ? alarms.gas

                        ? "alarm"

                        : t.gas_ready

                          ? "normal"

                          : "warning"

                      : "unavailable"

                  }

                />

                <Metric

                  name="Vibration RMS"

                  val={value(t.vibration_rms_g, "g")}

                  note="ADXL345 · recent activity"

                  status={

                    current &&

                    t.accelerometer_ok &&

                    alarms.suspected_earthquake != null

                      ? alarms.suspected_earthquake

                        ? "alarm"

                        : "normal"

                      : "unavailable"

                  }

                />

                <Metric

                  name="Structural tilt"

                  val={value(t.tilt_change_deg, "°")}

                  note={

                    t.tilt_valid

                      ? "Saved installation reference"

                      : "Measurement unavailable"

                  }

                  status={

                    current && t.tilt_valid && alarms.tilt != null

                      ? alarms.tilt

                        ? "alarm"

                        : "normal"

                      : "unavailable"

                  }

                />

              </div>

              <div className="two">

                <Chart

                  rows={history}

                  keys={["gas_adc_v"]}

                  unit="V"

                  title="Gas sensor response"

                  analysis={a}

                />

                <Chart

                  rows={history}

                  keys={["vibration_rms_g"]}

                  unit="g"

                  title="Vibration activity"

                />

              </div>

              <div className="two">

                <Forecast name="Gas" f={gasForecast} unit="V" />

                <Forecast name="Tilt" f={tiltForecast} unit="°" />

              </div>

              <section className="card">

                <div className="card-head">

                  <h3>Recent events</h3>

                  <button onClick={() => setPage("Alerts and Events")}>

                    View events

                  </button>

                </div>

                {eventTable(events.slice(0, 5))}

              </section>

            </>

          )}

          {page === "Gas Monitoring" && (

            <>

              {gasCards}

              <Chart

                rows={history}

                keys={["gas_adc_v"]}

                unit="V"

                title="Measured gas response and forecast"

                analysis={a}

              />

              <div className="two">

                <Chart

                  rows={history}

                  keys={["gas_response_delta_v"]}

                  unit="V"

                  title="Response above clean-air baseline"

                />

                <Forecast name="Gas" f={gasForecast} unit="V" />

              </div>

              <section className="card">

                <h3>Gas alarm history</h3>

                {eventTable(events.filter((e: Row) => e.type.includes("gas")))}

              </section>

            </>

          )}

          {page === "Earthquake and Vibration" && (

            <>

              <div className="metrics">

                <Metric

                  name="Vibration RMS"

                  val={value(t.vibration_rms_g, "g")}

                  note={"Accelerometer " + yes(t.accelerometer_ok)}

                />

                <Metric

                  name="Peak response"

                  val={value(t.vibration_peak_g, "g")}

                  note="Source reported peak"

                />

                <Metric

                  name="Recent median"

                  val={value(a?.vibration_last_60s?.median_g, "g")}

                  note={

                    "Recent maximum " +

                    value(a?.vibration_last_60s?.maximum_g, "g")

                  }

                />

              </div>

              <Chart

                rows={history}

                keys={["x", "y", "z"]}

                unit="g"

                title="Three-axis acceleration"

              />

              <div className="two">

                <Chart

                  rows={history}

                  keys={["vibration_rms_g"]}

                  unit="g"

                  title="Vibration RMS"

                />

                <Chart

                  rows={history}

                  keys={["vibration_peak_g"]}

                  unit="g"

                  title="Vibration peak"

                />

              </div>

              <p className="disclosure">

                Strong shaking detection reports movement at the sensor. The

                origin of shaking is unconfirmed.

              </p>

              <section className="card">

                {eventTable(

                  events.filter((e: Row) => e.type === "suspected_earthquake"),

                )}

              </section>

            </>

          )}

          {page === "Structural Tilt" && (

            <>

              <div className="two">

                {tiltVisual}

                <Forecast name="Tilt" f={tiltForecast} unit="°" />

              </div>

              <div className="metrics">

                <Metric

                  name="Reference calibration"

                  val={yes(t.calibration_valid)}

                  note="The installation reference is preserved"

                />

                <Metric

                  name="Tilt measurement"

                  val={yes(t.tilt_valid)}

                  note={

                    t.tilt_valid

                      ? "Embedded validity reported"

                      : "Unreliable motion or missing calibration"

                  }

                />

                <Metric

                  name="Rate of change"

                  val={value(tiltForecast.slope_per_minute, "°/min")}

                  note={

                    tiltForecast.available &&

                    tiltForecast.slope_per_minute > 0 &&

                    t.tilt_threshold_deg > t.tilt_change_deg

                      ? "Conditional threshold projection " +

                        value(

                          (t.tilt_threshold_deg - t.tilt_change_deg) /

                            tiltForecast.slope_per_minute,

                          "min",

                        )

                      : "Conditional threshold projection unavailable"

                  }

                />

              </div>

              <Chart

                rows={history}

                keys={["tilt_change_deg"]}

                unit="degrees"

                title="Structural tilt and forecast"

                analysis={a}

              />

              <p className="disclosure">

                Structural tilt monitoring provides a measured movement warning.

                Building collapse cannot be determined from this sensor alone.

              </p>

            </>

          )}

          {page === "Forecasting and Analytics" && (

            <>

              {filters}

              <div className="two">

                <Forecast name="Gas" f={gasForecast} unit="V" />

                <Forecast name="Tilt" f={tiltForecast} unit="°" />

              </div>

              <section className="card">

                <h3>Source forecast information</h3>

                <dl>

                  <dt>Horizon</dt>

                  <dd>{value(a?.horizon_s, "s", 0)}</dd>

                  <dt>Target time</dt>

                  <dd>{time(a?.projection_target_at)}</dd>

                  <dt>Generated</dt>

                  <dd>{time(a?.generated_at)}</dd>

                  <dt>Origin</dt>

                  <dd>

                    {a?.simulation_analysis

                      ? "Simulation persistence demonstration"

                      : "Embedded analysis output"}

                  </dd>

                </dl>

              </section>

              <div className="two">

                <Chart

                  rows={past}

                  keys={["gas_adc_v", "gas_response_delta_v"]}

                  unit="V"

                  title="Historical gas response"

                />

                <Chart

                  rows={past}

                  keys={["tilt_change_deg"]}

                  unit="degrees"

                  title="Historical tilt"

                />

              </div>

              <section className="card">

                <h3>Gas event analysis</h3>

                <dl>

                  {[

                    ["Gas events", stats.gas_events?.count],

                    [

                      "Average completed duration",

                      value(stats.gas_events?.average_duration_s, "s"),

                    ],

                    [

                      "Ongoing elevated duration",

                      value(stats.gas_events?.ongoing_duration_s, "s"),

                    ],

                    ["Maximum voltage", value(stats.gas_adc_v?.maximum, "V")],

                  ].map(([k, v]) => (

                    <React.Fragment key={k}>

                      <dt>{k}</dt>

                      <dd>{v ?? "Unavailable"}</dd>

                    </React.Fragment>

                  ))}

                </dl>

                <p>

                  {stats.gas_events?.recurring_hours_utc

                    ? "Event starts by UTC hour " +

                      JSON.stringify(stats.gas_events.recurring_hours_utc)

                    : "Insufficient events for recurring time-of-day patterns."}

                </p>

              </section>

              <section className="card">

                <h3>Forecast history and observed response</h3>

                <div className="table-wrap">

                  <table>

                    <thead>

                      <tr>

                        <th>Target time</th>

                        <th>Gas projection V</th>

                        <th>Observed V</th>

                        <th>Tilt projection °</th>

                      </tr>

                    </thead>

                    <tbody>

                      {forecasts.slice(0, 100).map((f, i) => {

                        const observed = past.find(

                          (r) =>

                            Math.abs(

                              Date.parse(r.timestamp) -

                                Date.parse(f.projection_target_at),

                            ) < 1500,

                        );

                        return (

                          <tr key={i}>

                            <td>{time(f.projection_target_at)}</td>

                            <td>{value(f.gas_adc_v_forecast?.projected)}</td>

                            <td>{value(observed?.gas_adc_v)}</td>

                            <td>

                              {value(f.tilt_change_deg_forecast?.projected)}

                            </td>

                          </tr>

                        );

                      })}

                    </tbody>

                  </table>

                </div>

              </section>

            </>

          )}

          {page === "Alerts and Events" && (

            <>

              <section className="card">

                <h2>Phone help requests</h2>

                <p>Messages logged on this laptop. No external emergency service is contacted.</p>

                {!(live.help_requests?.length) ? <p>No help requests in this mode.</p> :

                  <div className="table-wrap"><table><thead><tr><th>Time / source</th><th>Incident</th><th>Message</th><th>Status</th></tr></thead>

                  <tbody>{live.help_requests.map((request: any) => <tr key={request.request_id}>

                    <td>{new Date(request.timestamp).toLocaleString()} · {request.source}</td>

                    <td>{request.device_id} / {request.event_id}</td><td>{request.message}</td><td>{request.status}</td>

                  </tr>)}</tbody></table></div>}

              </section>

              {filters}

              <div className="toolbar">

                <select

                  aria-label="Event sort order"

                  value={sort}

                  onChange={(e) => setSort(e.target.value)}

                >

                  <option value="newest">Newest first</option>

                  <option value="oldest">Oldest first</option>

                </select>

                <input

                  aria-label="Search events"

                  placeholder="Search events…"

                  value={query}

                  onChange={(e) => setQuery(e.target.value)}

                />

                <select

                  aria-label="Event state"

                  value={eventFilter}

                  onChange={(e) => setEventFilter(e.target.value)}

                >

                  <option value="all">All events</option>

                  <option value="active">Active alerts</option>

                  <option value="resolved">Clear events</option>

                  <option value="acknowledged">Acknowledged</option>

                </select>

                <button onClick={() => download("events", "csv")}>

                  <Download size={16} /> CSV

                </button>

                <button onClick={() => download("events", "json")}>JSON</button>

              </div>

              <section className="card">{eventTable(filtered)}</section>

              <p className="disclosure">

                Acknowledgment records that an event was reviewed. Physical

                alarm state is controlled by the Raspberry Pi.

              </p>

            </>

          )}

          {page === "Historical Data" && (

            <>

              {filters}

              <div className="toolbar">

                <button onClick={() => download("telemetry", "csv")}>

                  Export telemetry CSV

                </button>

                <button onClick={() => download("telemetry", "json")}>

                  Export telemetry JSON

                </button>

              </div>

              <Chart

                rows={past}

                keys={["gas_adc_v", "gas_response_delta_v"]}

                unit="V"

                title="Gas history"

              />

              <div className="two">

                <Chart

                  rows={past}

                  keys={["vibration_rms_g", "vibration_peak_g"]}

                  unit="g"

                  title="Vibration history"

                />

                <Chart

                  rows={past}

                  keys={["tilt_change_deg"]}

                  unit="degrees"

                  title="Tilt history"

                />

              </div>

              <section className="card">

                <h3>Sensor availability in selected records</h3>

                <dl>

                  {Object.entries(stats.availability || {}).map(([k, v]) => (

                    <React.Fragment key={k}>

                      <dt>{label(k)}</dt>

                      <dd>

                        {typeof v === "number"

                          ? value(v * 100, "%", 1)

                          : "Unavailable"}

                      </dd>

                    </React.Fragment>

                  ))}

                </dl>

                <p>

                  {past.length} samples loaded · up to 10,000 samples per query.

                  Narrow the range for larger histories.

                </p>

              </section>

            </>

          )}

          {page === "Device Health" && (

            <section className="card">

              <h3>Device diagnostics</h3>

              <dl>

                {Object.entries({

                  device_id: t.device_id,

                  source: t.source,

                  connection: current

                    ? "Connected and current"

                    : "Unavailable or stale",

                  last_success: s.last_success,

                  telemetry_timestamp: t.timestamp,

                  uptime_s: t.uptime_s,

                  gas_sensor_ok: yes(t.gas_sensor_ok),

                  gas_ready: yes(t.gas_ready),

                  mq5_conditioned: yes(t.mq5_conditioned),

                  accelerometer_ok: yes(t.accelerometer_ok),

                  calibration_valid: yes(t.calibration_valid),

                  tilt_valid: yes(t.tilt_valid),

                  storage_ok: yes(t.storage_ok),

                  outputs_active: t.outputs_active,

                  ipc_messages_received: a?.ipc_messages_received,

                  analysis_generated_at: a?.generated_at,

                }).map(([k, v]) => (

                  <React.Fragment key={k}>

                    <dt>{label(k)}</dt>

                    <dd>{v == null ? "Unavailable" : String(v)}</dd>

                  </React.Fragment>

                ))}

              </dl>

            </section>

          )}

          {page === "Settings" && settings && (

            <>

              <section className="card">

                <h3>Local connection</h3>

                <p>

                  Open this address on your phone using the laptop's LAN IP in

                  place of localhost.

                </p>

                <code>{location.origin}</code>

                {network.urls.map((url: string) => (

                  <p key={url}>

                    <code>{url}</code>

                  </p>

                ))}

                <p>{network.note}</p>

                <p>

                  The server terminal lists available LAN addresses and the

                  pairing code.

                </p>

              </section>

              <section className="card">

                <h3>Source configuration</h3>

                <form

                  onSubmit={async (e) => {

                    e.preventDefault();

                    try {

                      await api("settings", settings, "PUT");

                      setMessage("Settings saved");

                    } catch (e) {

                      setError(String(e));

                    }

                  }}

                >

                  <div className="form-grid">

                    <label>

                      Source mode

                      <select

                        value={settings.mode}

                        onChange={(e) =>

                          setSettings({ ...settings, mode: e.target.value })

                        }

                      >

                        <option value="simulation">Simulation</option>

                        <option value="hardware">Hardware</option>

                      </select>

                    </label>

                    {Object.keys(settings)

                      .filter((k) => k !== "mode")

                      .map((k) => (

                        <label key={k}>

                          {label(k)}

                          <input

                            type={

                              k === "pi_token"

                                ? "password"

                                : typeof settings[k] === "number"

                                  ? "number"

                                  : "text"

                            }

                            step="any"

                            value={settings[k]}

                            onChange={(e) =>

                              setSettings({

                                ...settings,

                                [k]:

                                  typeof settings[k] === "number"

                                    ? Number(e.target.value)

                                    : e.target.value,

                              })

                            }

                          />

                        </label>

                      ))}

                  </div>

                  <button className="primary">Save settings</button>

                  <button

                    type="button"

                    onClick={() =>

                      api("connection/test", {})

                        .then((r) =>

                          setMessage(r.ok ? "Pi bridge responded" : r.detail),

                        )

                        .catch((e) => setError(e.message))

                    }

                  >

                    Test saved Pi connection

                  </button>

                </form>

              </section>

              <section className="card">

                <h3>Simulation controls</h3>

                <p>Demonstration scenarios run on the laptop.</p>

                <div className="toolbar">

                  <select

                    aria-label="Simulation scenario"

                    value={scenario}

                    onChange={(e) => setScenario(e.target.value)}

                  >

                    {sim.scenarios.map((v: string) => (

                      <option key={v} value={v}>

                        {label(v)}

                      </option>

                    ))}

                  </select>

                  <button className="primary" onClick={() => run("start")}>

                    Start scenario

                  </button>

                  <button onClick={() => run("stop")}>Stop</button>

                  <button onClick={() => run("reset")}>

                    Recover to normal

                  </button>

                </div>

              </section>

              <button

                onClick={() => {

                  localStorage.removeItem("safeplace-token");

                  token = "";

                  setPaired(false);

                }}

              >

                Unpair this browser

              </button>

            </>

          )}

          {message && (

            <div role="status" className="toast" onClick={() => setMessage("")}>

              {message} · dismiss

            </div>

          )}

          {detail && (

            <div className="modal">

              <section className="card">

                <h2>{label(detail.type)}</h2>

                <dl>

                  {Object.entries(detail).map(([k, v]) => (

                    <React.Fragment key={k}>

                      <dt>{label(k)}</dt>

                      <dd>{String(v ?? "Unavailable")}</dd>

                    </React.Fragment>

                  ))}

                </dl>

                <button onClick={() => setDetail(null)}>Close details</button>

              </section>

            </div>

          )}

        </main>

        <footer>

          SafePlace · Local environmental monitoring prototype{" "}

          <span>UTC storage / local display</span>

        </footer>

      </div>

    </div>

  );

}

createRoot(document.getElementById("root")!).render(<App />);
