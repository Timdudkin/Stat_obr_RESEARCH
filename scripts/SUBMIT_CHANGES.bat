@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0submit_changes.ps1"
set "RESULT=%ERRORLEVEL%"
pause
exit /b %RESULT%
