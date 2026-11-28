@echo off
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0language.ps1" -Action Restore
if errorlevel 1 (
    pause
    exit /b 1
)
pause
