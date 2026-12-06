#!/usr/bin/env bash
# Sets up the drawing medium's own little Python environment, with the two libraries it needs (numpy and Pillow).
# Run once from the plant-agent folder:   bash art/setup.sh
set -euo pipefail

cd "$(dirname "$0")"
echo "Making the drawing medium's Python environment (this takes a few minutes)..."
python3 -m venv .venv
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet "numpy>=1.24" "pillow>=10.1"
.venv/bin/python medium_cli.py --check
echo
echo "Done. Restart PlantBot so your plant can draw:   sudo systemctl restart plant"
