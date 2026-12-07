@echo off
rem Try PlantBot with a pretend brain: no key, no cost. The password is plantbot-demo.
cd /d "%~dp0"
title PlantBot (pretend brain)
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
echo Starting PlantBot with a pretend brain. Your browser will open in a moment.
echo The password is:  plantbot-demo
echo Keep this window open while you try it. Close it to stop.
echo.
:run
python serve.py --mock %OPEN%
if %errorlevel%==3 (
  set OPEN=
  goto run
)
echo.
pause
