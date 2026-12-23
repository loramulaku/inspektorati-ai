@echo off
rem Starts the backend (port 8000) and the frontend (port 5173, never another), each in its own window.
rem   start.bat       normal use / demo: the legal search's model stays loaded
rem   start.bat dev   while coding: the backend restarts on every saved file (--reload)

set "RELOAD="
if /i "%~1"=="dev" set "RELOAD= --reload"

sc query MySQL80 | "%SystemRoot%\System32\find.exe" "RUNNING" >nul
if errorlevel 1 (
    echo MySQL80 nuk eshte aktiv. Hape PowerShell si administrator dhe shkruaj: Start-Service MySQL80
    pause
    exit /b 1
)

rem An old backend / Vite still running would keep the ports: the new backend would not start and the
rem page would talk to the old code (STEP 36). Stop this project's old servers first (stop_servers.ps1).
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0stop_servers.ps1"
if errorlevel 1 (
    pause
    exit /b 1
)

start "Backend - 8000" /D "%~dp0backend" cmd /k "venv\Scripts\python.exe -m uvicorn app.main:app --port 8000%RELOAD%"
start "Frontend - 5173" /D "%~dp0frontend" cmd /k "npm run dev -- --open"
