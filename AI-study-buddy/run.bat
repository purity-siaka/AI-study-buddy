@echo off
setlocal
cd /d "%~dp0"
title Study Buddy

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo Python was not found. Install Python 3.10 or newer from https://www.python.org/downloads/
  echo Tick "Add python.exe to PATH" in the installer, then run this file again.
  goto :fail
)

if not exist .venv\Scripts\python.exe (
  echo Creating virtual environment...
  %PY% -m venv .venv || goto :fail
)
call .venv\Scripts\activate.bat

echo Checking dependencies (safe to re-run if your connection drops)...
python -m pip install --disable-pip-version-check --default-timeout=120 --retries 10 -r requirements.txt || goto :fail

python run.py
goto :eof

:fail
echo.
echo Setup did not finish. Check your internet connection and run this file again.
pause
