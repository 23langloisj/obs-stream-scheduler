@echo off
setlocal

echo ============================================
echo  OBS Stream Scheduler - Installer
echo ============================================
echo.

:: Get the directory where this script lives
set "SCRIPT_DIR=%~dp0"

:: Check Python is available
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found. Install Python 3.9+ and add it to PATH.
    pause
    exit /b 1
)

:: Create virtual environment
echo [1/3] Creating virtual environment...
if exist "%SCRIPT_DIR%venv" (
    echo       venv already exists, skipping.
) else (
    python -m venv "%SCRIPT_DIR%venv"
    if errorlevel 1 (
        echo ERROR: Failed to create virtual environment.
        pause
        exit /b 1
    )
)

:: Install dependencies
echo [2/3] Installing dependencies...
"%SCRIPT_DIR%venv\Scripts\pip.exe" install --quiet -r "%SCRIPT_DIR%requirements.txt"
if errorlevel 1 (
    echo ERROR: Failed to install dependencies.
    pause
    exit /b 1
)

:: Register Task Scheduler job
echo [3/3] Registering Windows Task Scheduler job...
set "PYTHONW=%SCRIPT_DIR%venv\Scripts\pythonw.exe"
set "SCRIPT=%SCRIPT_DIR%stream_scheduler.py"

:: Delete existing task if present (ignore errors)
schtasks /delete /tn "OBS Stream Scheduler" /f >nul 2>&1

schtasks /create ^
    /tn "OBS Stream Scheduler" ^
    /tr "\"%PYTHONW%\" \"%SCRIPT%\"" ^
    /sc onstart ^
    /ru "%USERNAME%" ^
    /rl highest ^
    /f

if errorlevel 1 (
    echo WARNING: Could not register Task Scheduler job.
    echo You may need to run this script as Administrator.
    echo You can still run stream_scheduler.py manually.
) else (
    echo       Task "OBS Stream Scheduler" registered to run at system startup.
)

echo.
echo ============================================
echo  Installation complete!
echo.
echo  Next steps:
echo    1. Edit config.yaml with your OBS WebSocket password
echo    2. Enable WebSocket in OBS: Tools ^> WebSocket Server Settings
echo    3. Test: venv\Scripts\python.exe stream_scheduler.py
echo ============================================
pause
