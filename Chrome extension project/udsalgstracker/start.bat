@echo off
REM Udsalgstracker - one-shot start script (Windows).
REM Double-click this file in Explorer, or run it from a cmd/PowerShell prompt.
REM
REM On first run this creates a local .venv and installs the Python deps.
REM On subsequent runs it just starts the backend.

setlocal
cd /d "%~dp0"

where python >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python is not installed or not on PATH.
    echo Install it from https://www.python.org/downloads/ and make sure
    echo "Add Python to PATH" is checked during setup.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\uvicorn.exe" (
    echo -^> First run: creating virtual environment in .venv\
    python -m venv .venv
    if errorlevel 1 (
        echo ERROR: failed to create virtual environment.
        pause
        exit /b 1
    )
    echo -^> Installing dependencies from requirements.txt
    ".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo ERROR: failed to install dependencies.
        pause
        exit /b 1
    )
    echo.
)

echo -^> Starting Udsalgstracker backend on http://127.0.0.1:8000
echo    (Press Ctrl+C to stop. Close this window when done.)
echo.
".venv\Scripts\uvicorn.exe" backend.main:app --host 127.0.0.1 --port 8000
