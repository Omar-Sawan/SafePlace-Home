#!/bin/bash
# Regression: pausing the host process must not create missing synthetic samples.
# This only tests --simulate. Hardware sample gaps must remain visible.
set -euo pipefail
test_root=$(mktemp -d)
sensor_pid=''
cleanup() {
    if [ -n "$sensor_pid" ]; then
        kill -CONT "$sensor_pid" 2>/dev/null || true
        kill "$sensor_pid" 2>/dev/null || true
        wait "$sensor_pid" 2>/dev/null || true
    fi
    if [ "${KEEP_TEST_DATA:-0}" = 1 ]; then
        echo "Timing artifacts: $test_root"
    else
        rm -rf "$test_root"
    fi
}
trap cleanup EXIT
sed "s|^data_dir=.*|data_dir=$test_root/data|" config/safeplace.conf > "$test_root/config"
./build/safeplace sensors --simulate --scenario normal --speed 10 --duration 90 \
    --config "$test_root/config" > "$test_root/sensors.log" 2>&1 &
sensor_pid=$!
for iteration in $(seq 1 20); do
    sleep .10
    kill -STOP "$sensor_pid"
    sleep .15
    kill -CONT "$sensor_pid"
done
wait "$sensor_pid"
sensor_pid=''
awk -F, '
    FNR == 1 {next}
    $3 > 5 {checked++; if ($15 != 1 || $9 == "nan") invalid++}
    END {
        printf "Stationary simulated readings after settling: %d checked, %d invalid\n", checked, invalid
        if (checked < 50 || invalid != 0) exit 1
    }
' "$test_root"/data/simulation/telemetry-*.csv
echo 'PASS: virtual simulation samples stay continuous across deliberate host scheduling pauses'
