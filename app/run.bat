@echo off
REM VaniFin launcher (Windows). Creates the virtual environment on first run.
cd /d "%~dp0"
if not exist .venv (
  echo Creating virtual environment...
  python -m venv .venv
  .venv\Scripts\python -m pip install -q -r requirements.txt
)
if not exist .env if exist .env.example (
  echo No .env found - running in OFFLINE mode. Copy .env.example to .env to enable the AI engine.
)
echo.
echo   VaniFin running at  http://localhost:8000   (open in Chrome or Edge)
echo.
cd backend
..\.venv\Scripts\python -m uvicorn main:app --host 0.0.0.0 --port 8000
