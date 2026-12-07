#!/bin/bash
# Double-click this on a Mac to start your plant. Keep the Terminal window open while you use it; close it to stop.
cd "$(dirname "$0")" || exit 1
if ! python3 -c "import sys; sys.exit(sys.version_info < (3, 10))" 2>/dev/null; then
  echo
  echo "Python 3.10 or newer isn't installed yet. Follow step 1 on the PlantBot page, then try again."
  read -r -p "Press Return to close." _
  exit 1
fi
export PLANTBOT_LAUNCHER=1
echo "Starting PlantBot. Your browser will open in a moment."
echo "Keep this window open while you use PlantBot. Close it to stop PlantBot."
OPEN=--open
while true; do
  python3 serve.py $OPEN
  code=$?
  [ "$code" -eq 3 ] || break   # 3 means the page asked for a restart with new settings
  OPEN=
done
read -r -p "PlantBot has stopped. Press Return to close." _
