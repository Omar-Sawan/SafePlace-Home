#!/bin/bash
# Application implementation is C++; this shell script runs end-to-end checks.
set -euo pipefail
test_root=$(mktemp -d)
analysis_pid=''
sensor_pid=''
cleanup() {
    if [ -n "$sensor_pid" ]; then kill "$sensor_pid" 2>/dev/null || true; fi
    if [ -n "$analysis_pid" ]; then kill "$analysis_pid" 2>/dev/null || true; fi
    wait 2>/dev/null || true
    if [ "${KEEP_TEST_DATA:-0}" = 1 ]; then
        echo "Test artifacts: $test_root"
    else
        rm -rf "$test_root"
    fi
}
trap cleanup EXIT
sed "s|^data_dir=.*|data_dir=$test_root/demo|" config/safeplace.conf > "$test_root/demo.conf"
./build/safeplace analyze --simulate --config "$test_root/demo.conf" > "$test_root/analysis.log" 2>&1 &
analysis_pid=$!
./build/safeplace sensors --simulate --scenario demo --speed 10 --duration 140 --config "$test_root/demo.conf" > "$test_root/sensors.log" 2>&1 &
sensor_pid=$!
wait "$sensor_pid"
sensor_pid=''
sleep 1
events=$(cat "$test_root"/demo/simulation/events-*.jsonl)
for kind in gas_detected suspected_earthquake tilt_threshold_exceeded sensor_fault alarm_test; do
    printf '%s\n' "$events" | grep -q "\"type\":\"$kind\",\"state\":\"started\""
    printf '%s\n' "$events" | grep -q "\"type\":\"$kind\",\"state\":\"cleared\""
done
grep -Eq '"ipc_messages_received":[1-9][0-9]*' "$test_root/demo/simulation/latest_analysis.json"
# Source shutdown must be visible to the still-running analysis process.
sleep 4
grep -q '"source_stale":true' "$test_root/demo/simulation/latest_analysis.json"
kill "$analysis_pid"
wait "$analysis_pid"
analysis_pid=''
# A sensor daemon must keep recording when analysis is absent.
sed "s|^data_dir=.*|data_dir=$test_root/normal|" config/safeplace.conf > "$test_root/normal.conf"
./build/safeplace sensors --simulate --scenario normal --speed 10 --duration 100 --config "$test_root/normal.conf" > "$test_root/normal.log" 2>&1
grep -q 'ipc_unavailable=' "$test_root/normal.log"
./build/safeplace analyze --simulate --config "$test_root/normal.conf" > "$test_root/replay.log" 2>&1 &
analysis_pid=$!
sleep 2
grep -q '"source_stale":true' "$test_root/normal/simulation/latest_analysis.json"
# Continued sensing after replay reconnects to IPC without either side losing history.
./build/safeplace sensors --simulate --scenario normal --speed 10 --duration 100 --config "$test_root/normal.conf" > "$test_root/reconnected.log" 2>&1 &
sensor_pid=$!
sleep 8
grep -q '"gas_adc_v_forecast":{"available":true' "$test_root/normal/simulation/latest_analysis.json"
grep -q '"tilt_change_deg_forecast":{"available":true' "$test_root/normal/simulation/latest_analysis.json"
# Exclusive lock prevents two programs driving the same GPIO lines.
if ./build/safeplace sensors --simulate --duration 1 --config "$test_root/normal.conf" > "$test_root/duplicate.log" 2>&1; then
    echo 'FAIL: duplicate sensor process was accepted'; exit 1
fi
wait "$sensor_pid"
sensor_pid=''
echo 'PASS: separate processes, real message queue IPC, all alarm types start/clear, stale detection, offline logging, replay, forecasts, reconnect and exclusive ownership'
