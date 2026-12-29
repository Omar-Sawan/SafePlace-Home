# Local API contract 1.0
Both frontends use the FastAPI API. Inspect /openapi.json or /docs for generated endpoint definitions. The production browser assets are served from /.

## Pairing and authentication
GET /api/health is public and returns service identity and API version. POST /api/pair accepts {"code":"CODE_FROM_TERMINAL"} and returns a token. Other REST calls require Authorization: Bearer TOKEN. Pairing attempts are limited per client address.

Connect to /ws/live and send {"token":"TOKEN"} as the first message within ten seconds. The server checks a browser Origin against its host. Native clients can omit Origin. A live frame has api_version, telemetry, analysis, status, history, events and server_time. Send the text ping for a pong object. Use reconnect delays instead of a tight retry loop.

## Endpoints
- GET /api/device returns latest telemetry, analysis and connection diagnostics.
- GET /api/live returns the same snapshot delivered over WebSocket.
- GET /api/telemetry/latest returns validated telemetry or null.
- GET /api/telemetry/history accepts source, start, end, limit and offset.
- GET /api/analysis/latest returns the current available/stale-masked analysis.
- GET /api/forecasts/history accepts the history filters.
- GET /api/events accepts history filters and returns acknowledgment metadata.
- GET /api/events/active returns the latest unmatched start events within the latest 10,000 event records.
- POST /api/events/{event_id}/acknowledge requires device_id and source query parameters.
- GET /api/statistics accepts source, start and end and summarizes at most 10,000 selected records.
- GET /api/settings and PUT /api/settings read/save validated source settings. Blank pi_token preserves the saved secret.
- GET /api/network lists candidate laptop LAN URLs.
- POST /api/connection/test checks the saved bridge address.
- GET /api/simulation lists scenarios and control state.
- POST /api/simulation accepts scenario and action (start, stop or reset).
- GET /api/export/telemetry and /api/export/events accept format=csv or json and the history filters.

History timestamps must include a timezone, such as 2026-01-01T00:00:00Z. Internal records are normalized to UTC. Defaults are source=current mode, limit=1000, offset=0. Maximum limit is 10,000. Iterate offsets for longer exports. Responses are newest first. Invalid ranges/timestamps return validation errors. CSV nested objects are JSON-encoded cells.

## Telemetry
Schema v1 accepts numeric/string 1 and string 1.0. Other versions are rejected pending an explicit adapter. Required fields are device_id, source (hardware or simulation), seq >= 0, and a valid timezone timestamp. Additional source fields are retained. Optional measurements and health flags default to null.

Sensor values include gas_adc_v, gas_response_delta_v, acceleration_g with x/y/z in g, vibration_rms_g, vibration_peak_g and tilt_change_deg. Health fields and alarms use the names from the requirements. When gas_sensor_ok is false/unknown, gas voltage and delta become null. When accelerometer_ok is false/unknown, acceleration and vibration become null. Invalid tilt or source-reported strong shaking makes tilt unavailable.

The demonstration also supplies gas_threshold_delta_v and tilt_threshold_deg. Verify actual threshold names against the original Pi source before relying on hardware threshold display.

## Events and analysis
Event fields include event_id, device_id, timestamp, source, type, state, value, detail, origin and confirmed_earthquake. Events from the Pi default to origin=embedded. Backend connection/freshness events use origin=backend. Simulation hazard transitions use origin=simulator. Severity is critical for hazard starts, warning for other starts and informational for clears.

Start/active and clear/end/resolved are supported lifecycle states. Verify actual embedded state names. The supplied event types gas_detected, suspected_earthquake and tilt_threshold_exceeded drive hazard notification behavior. These mappings require inspection against real records.

Forecast objects are under gas_adc_v_forecast and tilt_change_deg_forecast. The interface reads available, reason, current, projected, method, slope_per_minute, valid_samples, span_s, validation_mae and persistence_mae. The analysis wrapper supplies generated_at, projection_target_at, horizon_s, source_stale, ipc_messages_received and vibration_last_60s. Actual field names remain subject to validation against the missing original analysis output.

## Pi bridge API
GET /api/snapshot requires Authorization: Bearer SAFEPLACE_PI_TOKEN. Optional cursor pages events and history_cursor pages CSV history. Each response contains telemetry, analysis, events, history, cursor, history_cursor and read diagnostics. The latest telemetry comes from the newest complete records independently of historical backfill. No endpoint changes hardware state.

The CSV parser accepts dotted nested column names, including alarms.gas and acceleration_g.x, or CSV-escaped JSON object fields. Empty values, null and NaN become unavailable. Unsupported or malformed records are rejected downstream. Read the compatibility requirements above before deploying to real hardware.


## Android 1.1 responses and background polling
All endpoints below require the paired Bearer token.
- GET /api/mobile/alerts?since=<timezone-ISO-timestamp>&limit=100 returns unacknowledged hazard starts in the server's current mode, including starts followed by clear records. Limit is 1..500. Types: gas_detected, suspected_earthquake, tilt_threshold_exceeded. Supported start states: start, started, active.
- POST /api/help-requests accepts request_id (8..100 letters/digits/_/-), source (hardware/simulation), device_id, event_id and a nonblank message (max 500). The referenced event must be a hazard start. The server stores status=logged and external_emergency_service_contacted=false. A repeated request_id with identical content returns the same record; changed content returns 409. Missing event returns 404.
- GET /api/help-requests?source=simulation&limit=100 lists saved messages. Source defaults to the active mode. Messages use the existing log retention period.
- The live snapshot/WebSocket now includes help_requests for the active mode, visible in the dashboard Alerts and Events page.
- Existing POST /api/events/{event_id}/acknowledge?source=...&device_id=... records review, removes the event from mobile polling and does not change physical Pi alarm flags.

The Android service stores failed notification responses privately and retries the saved laptop/token with a stable request ID. It never reports success before an HTTP success response. No emergency service dispatch is implemented.
