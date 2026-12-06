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
set PLANTBOT_LAUNCHER=1
set OPEN=--open
echo Starting PlantBot. Your browser will open in a moment.
echo Keep this window open while you use PlantBot. Close it to stop PlantBot.
echo.
:run
python serve.py %OPEN%
rem PlantBot stops with code 3 when the page asks it to restart with new settings
if %errorlevel%==3 (
  set OPEN=
  goto run
)
echo.
pause
