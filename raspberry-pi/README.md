# Raspberry Pi file interface
network-service/bridge.py is a read-only standard-library Python HTTP service. It reads existing telemetry CSV, event JSONL and latest_analysis.json files and offers /api/snapshot.

The original SafePlace_Pi_v0.1 embedded project was not provided. Its src/, Makefile, safeplace.conf, regression tests and original systemd units are therefore absent from this delivery. The service template here belongs only to the new bridge.

Before hardware use, verify the parser and forecast/event mappings against real source data. See docs/API.md and docs/HARDWARE.md. Keep the existing sensor and analysis processes, System V IPC, installation reference and alarm services in their original repository. setup_pi.sh can invoke make there through SAFEPLACE_EMBEDDED_DIR.

Example Raspberry Pi commands are in the root README and docs/DEPLOYMENT.md. The bridge uses port 8081 by default and requires SAFEPLACE_PI_TOKEN.

