#!/usr/bin/env bash
# Sets up the sensor program's own little Python environment, with the one Bluetooth library it needs.
# Run once from the plant-agent folder:   bash sensors/setup.sh
set -euo pipefail

cd "$(dirname "$0")"
echo "Making the sensor's Python environment (this takes a minute or two)..."
python3 -m venv .venv
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet "bleak>=0.22"
echo
echo "Done. Next, find your sensor:"
echo "  sensors/.venv/bin/python sensors/flowercare.py --scan"
