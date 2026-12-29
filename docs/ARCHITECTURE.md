# Architecture
The local path is existing sensors → existing C++ sensor/alarm process → existing System V IPC → existing C++ analysis process → file bridge → FastAPI laptop server → WebSocket → React dashboard and Flutter app.

The original C++ project was unavailable during this delivery. No embedded process or queue implementation was inspected or replaced. The bridge's API is implemented against the schema in the supplied prompt. Hardware equivalence requires the original source and representative files.

## Responsibilities
The existing sensor process owns sampling, measured-value alarms, physical outputs, test button and telemetry/event files. The existing analysis process owns statistical forecasts and recent vibration statistics. The bridge reads outputs from files, with no IPC, GPIO or I2C access.

FastAPI polls at the configured interval, validates records and writes SQLite using worker threads. It stores source/device/timestamp/sequence identities to suppress repeated telemetry, including sequence resets with a new timestamp. Event identities use source, device and event ID. Source event IDs must be unique across reboots. The server strips unsupported probability fields from analysis and masks live forecasts when telemetry or analysis is stale.

WebSockets use an initial token message. Each client has a bounded latest 120-sample live view and latest 100 events. Historical APIs provide up to 10,000 records per page with offsets. React and Flutter use real records and unavailable gaps.

Simulation is a separate source namespace with deterministic inputs, transitions and clearly marked laptop persistence forecasts. Its IPC count is unavailable because simulation never runs the embedded queue.

## Reliability
SQLite WAL and unique keys support restart recovery and atomic acknowledgments. Configuration and clients persist in SQLite. A source failure changes connection status and records a backend connection event. Physical hazard state remains the last state reported by the Pi, with freshness visibly indicated.

The bridge reads complete records, ignores partial final lines, bounds snapshot sizes, handles rotation and retries inconsistent snapshots on the next poll. Telemetry history uses a cursor with file identity and byte offset. Invalid or rotated cursors cause safe resynchronization and laptop deduplication. On bridge restart, source files remain intact.

The event reader currently reads up to the last 16 MiB of each event JSONL file. Very large daily event files need source-specific archival synchronization. Single telemetry CSV records must occupy one physical line. CSV-escaped JSON is supported. Embedded multiline string fields require adapter extension.

No internet requests are needed during normal local operation. Optional cloud transport can be attached downstream of the laptop record stream. A course requirement for a cloud interface still needs its own implemented integration.
