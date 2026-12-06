#!/bin/bash
# Double-click this once on a Mac to set up the drawing tools (it downloads two free libraries, numpy and Pillow).
cd "$(dirname "$0")" || exit 1
echo "Setting up the drawing tools. This takes a few minutes; the window may sit still for a while."
if python3 -m venv art/.venv && art/.venv/bin/python -m pip install --quiet --upgrade pip \
   && art/.venv/bin/python -m pip install --quiet "numpy>=1.24" "pillow>=10.1" && art/.venv/bin/python art/medium_cli.py --check; then
  echo
  echo "Done. If PlantBot is running, close its window and start it again so your plant can draw."
else
  echo
  echo "Something went wrong. Check your internet connection and double-click this file again."
fi
read -r -p "Press Return to close." _
