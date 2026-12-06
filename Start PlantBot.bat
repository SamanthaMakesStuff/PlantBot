@echo off
rem Double-click this to start your plant. Keep the black window open while you use it; close it to stop.
cd /d "%~dp0"
title PlantBot
python --version >nul 2>&1
if errorlevel 1 (
  echo.
  echo Python isnt installed yet, or was installed without "Add python.exe to PATH".
  echo Follow step 1 on the PlantBot page, then try again.
  echo.
  pause
  exit /b
)
if not exist .env (
  echo.
  echo PlantBot isnt set up yet. Double-click "Set up PlantBot" first.
  echo.
  pause
  exit /b
)
echo Starting PlantBot. Your browser will open in a moment.
echo Keep this window open while you use PlantBot. Close it to stop PlantBot.
echo.
python serve.py --open
echo.
pause
