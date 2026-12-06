@echo off
setlocal
cd /d "%~dp0"

where py.exe >nul 2>&1
if errorlevel 1 (
    echo Python Launcher (py.exe) not found. Install Python 3.10 or later.
    pause
    exit /b 1
)

powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath 'py.exe' -ArgumentList '-3 fan_control.py' -WorkingDirectory '%CD%' -Verb RunAs"
