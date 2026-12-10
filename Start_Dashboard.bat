
@echo off
setlocal
cd /d "%~dp0"
title Indian Power Intelligence - Dashboard

echo.
echo  ===============================================
echo    Indian Power Intelligence - Analytics Dashboard
echo  ===============================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo Creating Python environment...
    py -3 -m venv .venv
    if errorlevel 1 goto :fail
)

".venv\Scripts\python.exe" -c "import flask, pandas, requests, dotenv" >nul 2>nul
if errorlevel 1 (
    echo Installing required packages...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto :fail
)

echo.
echo Starting dashboard...
echo Open http://127.0.0.1:8050
echo Keep this window open.
echo.

".venv\Scripts\python.exe" dashboard\server.py

echo.
pause
exit /b 0

:fail
echo.
echo Setup failed. Check the error above.
pause
exit /b 1
