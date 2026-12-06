@echo off
rem Double-click this once to create your settings file. It opens in Notepad for you to fill in.
cd /d "%~dp0"
title Set up PlantBot
python --version >nul 2>&1
if errorlevel 1 (
  echo.
  echo Python isnt installed yet, or was installed without "Add python.exe to PATH".
  echo Follow step 1 on the PlantBot page, then double-click this file again.
  echo.
  pause
  exit /b
)
if not exist .env copy .env.example .env >nul
echo.
echo Your settings file is opening in Notepad.
echo Fill it in as the PlantBot page shows, then choose File, Save, and close Notepad.
echo.
notepad .env
echo All done. Now double-click "Start PlantBot".
echo.
pause
