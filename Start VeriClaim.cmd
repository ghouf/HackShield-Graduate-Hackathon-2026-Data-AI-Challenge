@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Create the Python environment first. See README.md for setup.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m vericlaim.ui --open --port 0
if errorlevel 1 pause
