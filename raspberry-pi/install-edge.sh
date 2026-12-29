#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
python3 -m venv .venv
.venv/bin/python -m pip install -r raspberry-pi/requirements-edge.txt
if [[ "${1:-}" == '--hardware' ]]; then
  .venv/bin/python -m pip install -r raspberry-pi/requirements-hardware.txt
fi
echo 'Installed software. No pins or hardware outputs have been enabled.'
echo 'Configure pi-config.json, then bash raspberry-pi/start-edge.sh'
