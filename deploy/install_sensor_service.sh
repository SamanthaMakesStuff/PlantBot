#!/usr/bin/env bash
# Makes the plant sensor reader start by itself when the Raspberry Pi boots, and restart if it stops.
# Run once from the plant-agent folder, after sensors/setup.sh:   bash deploy/install_sensor_service.sh
set -euo pipefail

DIR="$(cd "$(dirname "$0")/.." && pwd)"
USER_NAME="$(id -un)"
PYTHON="$DIR/sensors/.venv/bin/python"

if [ ! -x "$PYTHON" ]; then
  echo "The sensor isn't set up yet. Run this first:  bash sensors/setup.sh"; exit 1
fi

sudo tee /etc/systemd/system/plant-sensor.service >/dev/null <<EOF
[Unit]
Description=Plant sensor reader (Flower Care over Bluetooth)
After=bluetooth.target
Wants=bluetooth.target

[Service]
Type=simple
User=$USER_NAME
WorkingDirectory=$DIR
ExecStart=$PYTHON $DIR/sensors/flowercare.py
Restart=on-failure
RestartSec=60

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now plant-sensor.service
sleep 2
sudo systemctl --no-pager --lines=8 status plant-sensor.service || true
echo
echo "Done. Useful commands:"
echo "  sudo journalctl -u plant-sensor -n 20   (the latest readings)"
echo "  sudo systemctl restart plant-sensor     (after changing .env)"
