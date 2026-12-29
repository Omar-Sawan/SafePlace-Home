#!/usr/bin/env bash
set -euo pipefail
project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ "$(uname -s)" != Linux ]]; then echo "Run this on Raspberry Pi OS."; exit 1; fi
echo "Platform $(uname -m)"
command -v python3 >/dev/null || { echo "Install Python 3 using Raspberry Pi OS packages."; exit 1; }
if [[ -n "${SAFEPLACE_EMBEDDED_DIR:-}" ]]; then
  [[ -f "$SAFEPLACE_EMBEDDED_DIR/Makefile" ]] || { echo "Embedded Makefile missing"; exit 1; }
  make -C "$SAFEPLACE_EMBEDDED_DIR"
  echo "Embedded build completed. Existing embedded services retain their configuration."
else
  echo "Original SafePlace_Pi_v0.1 source is absent. Bridge setup only."
  echo "Set SAFEPLACE_EMBEDDED_DIR to the existing repository to build it."
fi
echo "Use scripts/start_pi.sh with SAFEPLACE_DATA_DIR and SAFEPLACE_PI_TOKEN."
echo "For startup service, configure raspberry-pi/systemd/safeplace-bridge.service.example using docs/DEPLOYMENT.md."


if [[ "${SAFEPLACE_INSTALL_SERVICE:-0}" == 1 ]]; then
  : "${SAFEPLACE_DATA_DIR:?Set SAFEPLACE_DATA_DIR to the existing hardware data folder}"
  : "${SAFEPLACE_PI_TOKEN:?Set a bridge token before service setup}"
  [[ "$SAFEPLACE_PI_TOKEN" =~ ^[A-Za-z0-9_-]{24,}$ ]] || { echo "Use a token of at least 24 letters, digits, underscores or hyphens."; exit 1; }
  service_user="$(id -un)"
  if [[ "$service_user" == root ]]; then echo "Run as the normal Pi user with sudo available."; exit 1; fi
  temporary_dir="$(mktemp -d)"
  trap 'rm -f "$temporary_dir/bridge.env" "$temporary_dir/bridge.service"; rmdir "$temporary_dir"' EXIT
  printf 'SAFEPLACE_PI_TOKEN=%s\n' "$SAFEPLACE_PI_TOKEN" > "$temporary_dir/bridge.env"
  chmod 600 "$temporary_dir/bridge.env"
  cat > "$temporary_dir/bridge.service" <<EOF
[Unit]
Description=SafePlace read-only local file bridge
After=network.target
[Service]
User=$service_user
EnvironmentFile=/etc/safeplace-bridge.env
ExecStart=/usr/bin/python3 "$project_root/raspberry-pi/network-service/bridge.py" --data "$SAFEPLACE_DATA_DIR" --port ${SAFEPLACE_PI_PORT:-8081}
Restart=on-failure
RestartSec=3
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=read-only
PrivateTmp=true
[Install]
WantedBy=multi-user.target
EOF
  if [[ ! -e /etc/safeplace-bridge.env ]]; then
    sudo install -m 600 "$temporary_dir/bridge.env" /etc/safeplace-bridge.env
  else
    echo "Keeping existing /etc/safeplace-bridge.env. Use its saved token in the dashboard."
  fi
  if [[ ! -e /etc/systemd/system/safeplace-bridge.service ]]; then
    sudo install -m 644 "$temporary_dir/bridge.service" /etc/systemd/system/safeplace-bridge.service
  else
    echo "Keeping the existing bridge unit. Inspect its paths if you moved the project."
  fi
  sudo systemctl daemon-reload
  sudo systemctl enable --now safeplace-bridge
  sudo systemctl status --no-pager safeplace-bridge
fi
