@echo off
setlocal EnableExtensions
echo ==================================================
echo   JARVIS - Stopping Independent Services
echo ==================================================

call :KillPort 8000 "FastAPI Backend"
call :KillPort 3001 "WhatsApp Bridge"
call :KillPort 5173 "React Frontend"

echo.
echo Done. Verifying ports...
call "%~dp0CHECK_JARVIS.bat"
goto :eof

:KillPort
set "PORT=%~1"
set "NAME=%~2"
set "FOUND=0"
for /f "tokens=5" %%P in ('netstat -ano ^| findstr ":%PORT% " ^| findstr "LISTENING"') do (
    if not "%%P"=="0" (
        set "FOUND=1"
        echo [STOP] Stopping %NAME% [port %PORT%, PID %%P]...
        taskkill /PID %%P /T /F >nul 2>&1
    )
)
if "%FOUND%"=="0" (
    echo [IDLE] %NAME% is not running on port %PORT%.
)
goto :eof
