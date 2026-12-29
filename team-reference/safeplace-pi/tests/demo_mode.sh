#!/bin/bash
set -euo pipefail
test_root=$(mktemp -d)
analysis_pid=''
cleanup() {
    if [ -n "$analysis_pid" ]; then
        kill "$analysis_pid" 2>/dev/null || true
        wait "$analysis_pid" 2>/dev/null || true
    fi
    rm -rf "$test_root"
}
trap cleanup EXIT
sed "s|^data_dir=.*|data_dir=$test_root/data|" config/demo.conf > "$test_root/demo.conf"
./build/safeplace calibrate-tilt --simulate --config "$test_root/demo.conf"
grep -q '^tilt-only ' "$test_root/data/simulation/calibration.txt"
./build/safeplace analyze --simulate --config "$test_root/demo.conf" > "$test_root/analysis.log" 2>&1 &
analysis_pid=$!
./build/safeplace sensors --simulate --scenario gas --speed 10 --duration 40 \
    --config "$test_root/demo.conf" > "$test_root/sensors.log" 2>&1
sleep 1
grep -q '"gas_demo_mode":true' "$test_root/data/simulation/latest.json"
grep -q '"gas_measurement_quality":"uncalibrated_demo"' "$test_root/data/simulation/latest.json"
grep -q '"gas_alarm_enabled":true' "$test_root/data/simulation/latest.json"
grep -q '"type":"gas_detected","state":"started"' "$test_root"/data/simulation/events-*.jsonl
grep -Eq '"ipc_messages_received":[1-9][0-9]*' "$test_root/data/simulation/latest_analysis.json"
grep -q 'gas_demo_mode,gas_alarm_enabled' "$test_root"/data/simulation/telemetry-v2-*.csv
echo 'PASS: explicit demo labels, alarm event, v2 IPC/CSV and independent tilt calibration CLI'
