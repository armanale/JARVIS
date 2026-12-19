@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
set "LOG_DIR=%ROOT%\logs"
if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"

echo ==================================================
echo   JARVIS - Starting Independent Services
echo ==================================================
echo Logs directory: %LOG_DIR%
echo.

:: 1. Backend (FastAPI on port 8000)
netstat -ano | findstr ":8000 " | findstr "LISTENING" >nul 2>&1
if %errorlevel%==0 (
    echo [SKIP] Backend is already listening on port 8000.
) else (
    if not exist "%ROOT%\backend\.venv\Scripts\uvicorn.exe" (
        echo [ERROR] Missing %ROOT%\backend\.venv\Scripts\uvicorn.exe
    ) else (
        echo [START] Launching FastAPI Backend on port 8000...
        powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\scripts\launch_service.ps1" -Command ".venv\Scripts\python.exe -u -m uvicorn app.main:app --host 0.0.0.0 --port 8000" -WorkDir "%ROOT%\backend" -LogFile "%LOG_DIR%\backend.log"
    )
)

:: 2. WhatsApp Bridge (Baileys on port 3001)
netstat -ano | findstr ":3001 " | findstr "LISTENING" >nul 2>&1
if %errorlevel%==0 (
    echo [SKIP] WhatsApp Bridge is already listening on port 3001.
) else (
    echo [START] Launching WhatsApp Baileys Bridge on port 3001...
    powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\scripts\launch_service.ps1" -Command "node dist\index.js" -WorkDir "%ROOT%\whatsapp-service" -LogFile "%LOG_DIR%\whatsapp.log"
)

:: 3. Frontend (React Vite on port 5173)
netstat -ano | findstr ":5173 " | findstr "LISTENING" >nul 2>&1
if %errorlevel%==0 (
    echo [SKIP] Frontend is already listening on port 5173.
) else (
    echo [START] Launching React Frontend on port 5173...
    powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\scripts\launch_service.ps1" -Command "npm.cmd run dev" -WorkDir "%ROOT%\frontend" -LogFile "%LOG_DIR%\frontend.log"
)

echo.
echo Waiting up to 18 seconds for services to bind ports...
ping -n 19 127.0.0.1 >nul

call "%ROOT%\CHECK_JARVIS.bat"
endlocal
