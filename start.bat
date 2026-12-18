@echo off
title PartBridge AI
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo Python was not found. Install it from https://www.python.org/downloads/
  echo and tick "Add python.exe to PATH" during setup. Then double-click this file again.
  pause
  exit /b 1
)


if not exist .venv (
  echo First run: setting up, this takes 1-2 minutes...
  python -m venv .venv
)
call .venv\Scripts\activate.bat
python -m pip install -q --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
  echo Installing packages failed. Check your internet connection and try again.
  pause
  exit /b 1
)
echo.
echo PartBridge AI is starting at http://127.0.0.1:8000
echo Keep this window open while you use the app. Close it to stop.
start "" cmd /c "timeout /t 4 >nul & start http://127.0.0.1:8000"
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
pause
