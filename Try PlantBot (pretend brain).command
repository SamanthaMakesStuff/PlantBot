#!/bin/bash
# Try PlantBot on a Mac with a pretend brain: no key, no cost. The password is plantbot-demo.
cd "$(dirname "$0")" || exit 1
if ! python3 -c "import sys; sys.exit(sys.version_info < (3, 10))" 2>/dev/null; then
  echo
  echo "Python 3.10 or newer isn't installed yet. Follow step 1 on the PlantBot page, then try again."
  read -r -p "Press Return to close." _
  exit 1
fi
export PLANTBOT_LAUNCHER=1
echo "Starting PlantBot with a pretend brain. Your browser will open in a moment."
echo "The password is:  plantbot-demo"
echo "Keep this window open while you try it. Close it to stop."
OPEN=--open
while true; do
  python3 serve.py --mock $OPEN
  [ "$?" -eq 3 ] || break
  OPEN=
done
