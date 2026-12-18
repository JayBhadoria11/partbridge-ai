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

rem ---- one-time Gemini API key setup (for reading photos of paper registers) ----
if exist .env goto setup_done
echo.
echo ==============================================================
echo  Optional: paste your Gemini API key to read register photos.
echo  Get a free key at https://aistudio.google.com/apikey
echo  Right-click in this window to paste, then press Enter.
echo  Or just press Enter to skip (you can add it later in the app).
echo ==============================================================
set "GKEY="
set /p "GKEY=Gemini API key: "
if not defined GKEY goto key_skipped
> .env echo GEMINI_API_KEY=%GKEY%
echo Key saved in .env (this file is never uploaded to GitHub).
goto setup_done
:key_skipped
> .env echo # GEMINI_API_KEY= (skipped; add it on the Supplier page)
:setup_done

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
