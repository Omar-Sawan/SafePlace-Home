# Deterministic simulation
The backend owns a Simulator instance and calls sample at the configured interval. The scenario API accepts normal, gas_leak, persistent_gas, strong_shaking, gradual_tilt, tilt_alarm, multiple_hazards, sensor_failure, warm_up, missing_calibration, alarm_test, stale, disconnect and recovery.

Scenario inputs use fixed values or a deterministic sine response indexed by sequence. Every emitted record says source=simulation. UTC timestamps and IDs are generated at runtime. A scenario remains active until another is chosen. Recovery and normal both clear the relevant flags.

Simulation persistence forecasts use the current valid value at a 30-second target. MAE is unavailable until targets mature and can be compared with valid observations. Simulator analysis is labeled in its payload. Hardware mode reads the Pi analysis and does not run this forecast routine.

No hardware driver, GPIO library or Pi control endpoint is used. Tests are in backend/tests/test_system.py.

