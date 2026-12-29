#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
if [[ ! -f pi-config.json ]]; then
  echo 'Copy raspberry-pi/edge-config.example.json to pi-config.json and configure it first.'
  exit 1
fi
exec .venv/bin/python -m edge.agent --config pi-config.json
