@echo off
setlocal EnableExtensions
set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"

echo ==================================================
echo   JARVIS - Live Service Status Check
echo ==================================================

call :CheckPort 8000 "FastAPI Backend  [http://127.0.0.1:8000]"
call :CheckPort 3001 "WhatsApp Bridge  [http://127.0.0.1:3001]"
call :CheckPort 5173 "React Frontend   [http://localhost:5173]"

echo.
echo --- Backend Health Endpoint ---
powershell -NoProfile -ExecutionPolicy Bypass -Command "try { $h = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/health' -TimeoutSec 15; Write-Host ('API:       ' + $h.backend.status); Write-Host ('SQLite:    ' + $h.sqlite.status + ' [' + $h.sqlite.engine + ']'); Write-Host ('Gemini AI: ' + $h.gemini.status + ' [' + $h.gemini.model + ']'); Write-Host ('WhatsApp:  ' + $h.whatsapp.status); Write-Host ('Scheduler: ' + $h.scheduler.status + ' [jobs=' + $h.scheduler.active_jobs + ', tz=' + $h.scheduler.timezone + ']') } catch { Write-Host 'Backend /api/health unreachable.' }"

echo.
echo Logs folder: %ROOT%\logs
echo Note: Services run locally on this PC and stop if the PC is shut down.
goto :eof

:CheckPort
set "PORT=%~1"
set "LABEL=%~2"
set "PID_FOUND="
for /f "tokens=5" %%P in ('netstat -ano ^| findstr ":%PORT% " ^| findstr "LISTENING"') do (
    if not "%%P"=="0" set "PID_FOUND=%%P"
)
if not defined PID_FOUND goto :PortOffline
echo [ONLINE]  %LABEL% - PID %PID_FOUND%
goto :eof

:PortOffline
echo [OFFLINE] %LABEL%
goto :eof
