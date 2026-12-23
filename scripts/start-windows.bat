@echo off
rem Starts CLEM on Windows without Docker. Needs uv. Run it again any time.
cd /d "%~dp0.."
if not exist .env (
  echo The .env file is missing. Copy .env.example to .env and fill it in first.
  pause
  exit /b 1
)
where uv >nul 2>nul
if errorlevel 1 (
  echo Please install uv first. In PowerShell, run: winget install --id=astral-sh.uv -e
  echo Then open a new window and start this file again.
  pause
  exit /b 1
)
echo CLEM is starting. The first start takes a few minutes.
echo Open http://localhost:8000 when you see "CLEM is ready". To stop it, press Ctrl+C.
cd backend
uv run --frozen --no-dev uvicorn app.main:app --port 8000
pause
