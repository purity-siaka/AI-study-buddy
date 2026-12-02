@echo off
setlocal
cd /d "%~dp0"

if not exist .venv (
  echo Creating virtual environment...
  py -3 -m venv .venv || python -m venv .venv || goto :fail
)
call .venv\Scripts\activate.bat

echo Installing dependencies (safe to re-run if your connection drops)...
python -m pip install --default-timeout=120 --retries 10 -r requirements.txt || goto :fail

if not exist .env (
  copy .env.example .env >nul
  echo.
  echo Created .env. Paste your API key into it, save, then run this file again.
  notepad .env
  goto :eof
)

echo Starting Study Buddy at http://127.0.0.1:8000  (Ctrl+C to stop)
start "" cmd /c "timeout /t 3 >nul & start http://127.0.0.1:8000"
python -m uvicorn app.main:app --reload --port 8000
goto :eof

:fail
echo.
echo Setup failed. Check your internet connection and run this file again.
pause
