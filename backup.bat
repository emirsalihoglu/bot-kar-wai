@echo off
REM Saves an extra copy of the database into data\backups. Safe while the bot is running.
title Bot Kar-Wai backup
cd /d "%~dp0"
"venv\Scripts\python.exe" -m bot.backup
echo.
pause
