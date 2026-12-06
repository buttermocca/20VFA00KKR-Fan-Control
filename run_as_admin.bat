@echo off
setlocal
cd /d "%~dp0"

where py.exe >nul 2>&1
if not errorlevel 1 goto :launch

echo Python Launcher py.exe not found.
echo Install Python 3.10 or later with the Python Launcher enabled.
pause
exit /b 1

:launch
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath 'py.exe' -ArgumentList '-3 fan_control.py' -WorkingDirectory '%CD%' -Verb RunAs"
if errorlevel 1 goto :launch_failed
exit /b 0

:launch_failed
echo Failed to start the elevated app. Check PowerShell and Python installation.
pause
exit /b 1
