@echo off
rem Double-click this once to set up the drawing tools (it downloads two free libraries, numpy and Pillow).
cd /d "%~dp0"
title Set up drawing for PlantBot
python --version >nul 2>&1
if errorlevel 1 (
  echo.
  echo Python isnt installed yet. Follow step 1 on the PlantBot page first.
  echo.
  pause
  exit /b
)
echo Setting up the drawing tools. This takes a few minutes; the window may sit still for a while.
python -m venv art\.venv
art\.venv\Scripts\python -m pip install --quiet --upgrade pip
art\.venv\Scripts\python -m pip install --quiet "numpy>=1.24" "pillow>=10.1"
art\.venv\Scripts\python art\medium_cli.py --check
if errorlevel 1 (
  echo.
  echo Something went wrong. Check your internet connection and double-click this file again.
) else (
  echo.
  echo Done. If PlantBot is running, close its window and start it again so your plant can draw.
)
echo.
pause
