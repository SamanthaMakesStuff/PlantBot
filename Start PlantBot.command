#!/bin/bash
# Double-click this on a Mac to start your plant. Keep the Terminal window open while you use it; close it to stop.
cd "$(dirname "$0")" || exit 1
if ! python3 -c "import sys; sys.exit(sys.version_info < (3, 10))" 2>/dev/null; then
  echo
  echo "Python 3.10 or newer isn't installed yet. Follow step 1 on the PlantBot page, then try again."
  read -r -p "Press Return to close." _
  exit 1
fi
if [ ! -f .env ]; then
  cp .env.example .env
  open -e .env
  echo
  echo "Your settings file has opened in TextEdit. Fill it in as the PlantBot page shows,"
  echo "save it (File, Save), close TextEdit, then double-click Start PlantBot again."
  read -r -p "Press Return to close." _
  exit 0
fi
echo "Starting PlantBot. Your browser will open in a moment."
echo "Keep this window open while you use PlantBot. Close it to stop PlantBot."
python3 serve.py --open
