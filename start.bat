@echo off
REM Starts the bot. Double-click to run; close the window or press Ctrl+C to stop.
title Bot Kar-Wai
cd /d "%~dp0"
if not exist "venv\Scripts\python.exe" (
    echo venv folder not found. Create it first: python -m venv venv
    pause
    exit /b 1
)
"venv\Scripts\python.exe" main.py
echo.
pause
