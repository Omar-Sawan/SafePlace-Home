# Raspberry Pi software architecture

## Process separation

```mermaid
flowchart TD
    S["MQ-5, ADS1115 and ADXL345"] --> C["C++ sensor and alarm process"]
    B["Test button"] --> C
    C --> A["LED and buzzer"]
    C --> L["Telemetry and event files"]
    C --> Q["Linux message queue"]
    Q --> R["C++ analysis process"]
    L --> R
    R --> F["Forecast and history summaries"]
```

Both processes run the same compiled executable with different subcommands.
They have different PIDs, lifetimes and responsibilities. Two functions or two
threads inside one process would not satisfy this demonstration of IPC.

The sensor process alone owns the I²C bus and GPIO outputs. It reads ADC values
approximately four times per second and acceleration up to its configured
100 Hz data-ready rate. Alarm evaluation runs on received values using monotonic
time. UTC wall time is attached to recorded observations. Summary telemetry is
saved about once per second. Events save starts/clears rather than a duplicate
alarm event every sample. Outputs are updated before recording or sending IPC.

The analysis process receives fixed-size versioned `Frame` messages through a
Linux System V message queue. `ftok` uses `ipc.key` in the selected source-mode
data directory. The queue has permissions 0600, so both processes run as the
same Linux user. No network ports are exposed. `ipcs -q` shows the real queue.

Frame messages carry current measurements and notify the reader that data is
available. Durable CSV is the history authority for analysis. A full/missing
queue does not stall the sender: `msgsnd(..., IPC_NOWAIT)` fails immediately,
and saved records remain available for replay. The receiver reads newly appended
rows, including after a restart, and records the count of messages received.
It also periodically checks for rows if a notification is missed.

The IPC ABI is local to this executable build, not a public network protocol.
Rebuild/restart both processes together after changing the frame layout.
The receiver owns/removes its queue at normal shutdown; a restarted receiver
drains stale notifications. File locks prevent duplicate control or analysis
instances for the same data directory. Do not use multiple configs/data folders
to drive the same physical GPIO lines.

## Alarm state machine

Each hazard has its own high threshold, lower clear threshold, confirmation
dwell and clear dwell. Intermediate values retain the current state. Missing
data cancels a pending transition but does not clear an active hazard. Valid tilt
is gated separately from shaking, so motion cannot be silently converted to a
trustworthy structural angle.

All active hazards are OR-ed for LED/buzzer control. A button test adds a separate
two-second output request. Fault chirps use the same outputs but are shorter.
The system is not hard real-time: operating-system scheduling, I²C retries and
SD-card IO may introduce delays. Test actual detection latency on the Pi.

## Storage and future integration boundary

Events are JSON Lines; summaries are daily CSV; latest status/analysis are JSON
snapshots replaced atomically. Each record identifies source mode. Invalid
measurements are JSON null and CSV `nan`; they must not be displayed as zero.

The future dashboard/mobile backend should consume this schema through a
separate authenticated API; the files themselves are not a network API. Add
the cloud publishing process later. None of these consumers should own alarm
GPIO or be able to erase a persistent hazard merely by acknowledging a message.

Potential future endpoints: current status, bounded history queries, event
history and analysis. These endpoints are design notes only, not implemented
HTTP routes. No dashboard or mobile app is included in this package.

## Failure boundaries

| Failure | Present behavior |
| --- | --- |
| Analysis stops | Local control continues; telemetry/events continue recording |
| Queue fills or is absent | Nonblocking send fails; logs retain history |
| I²C device stops responding | Invalid/stale values, fault indication; active hazard remains latched |
| Sensor reconnects | Drivers retry initialization; fresh data must satisfy clear dwell |
| No installation reference | Tilt unavailable; no automatic startup zeroing |
| Motion/shaking | Tilt unavailable until quiet settling |
| Sensor process stops | Analysis becomes stale after three wall-clock seconds |
| Disk write fails | Error printed, storage flag/fault indication; no guarantee that event is retained |
| Clean shutdown | Outputs released; active hazard state remains saved |
| Power loss | No alarms possible without power; buffered data/state can be lost |

GPIO output failure terminates the process with an error; systemd can restart it,
but there is no independent alarm circuit. ADC communication success cannot
validate the MQ-5 heater, gas calibration or analog lead integrity.
