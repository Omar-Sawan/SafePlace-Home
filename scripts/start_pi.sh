#!/usr/bin/env bash
set -euo pipefail
project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
: "${SAFEPLACE_DATA_DIR:?Set SAFEPLACE_DATA_DIR to the existing data/hardware directory}"
: "${SAFEPLACE_PI_TOKEN:?Set SAFEPLACE_PI_TOKEN to your bridge secret}"
exec python3 "$project_root/raspberry-pi/network-service/bridge.py" --data "$SAFEPLACE_DATA_DIR" --port "${SAFEPLACE_PI_PORT:-8081}"

