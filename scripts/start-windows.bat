@echo off
rem Starts CLEM on Windows without Docker. Needs Python 3.12 or newer. Run it again any time.
cd /d "%~dp0.."
if not exist .env (
  echo The .env file is missing. Copy .env.example to .env and fill it in first.
  pause
  exit /b 1
)
if not exist .venv (
  echo Setting up for the first time. This takes a few minutes.
  py -3 -m venv .venv || (echo Please install Python from https://www.python.org/downloads/ & pause & exit /b 1)
)
.venv\Scripts\python -m pip install --quiet --disable-pip-version-check -r backend\requirements.txt || (pause & exit /b 1)
echo.
echo CLEM is starting. Open http://localhost:8000 when you see "CLEM is ready".
echo To stop it, press Ctrl+C.
cd backend
..\.venv\Scripts\python -m uvicorn app.main:app --port 8000
pause
