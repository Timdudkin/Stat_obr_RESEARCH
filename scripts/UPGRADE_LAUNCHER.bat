@echo off
setlocal
where py >nul 2>nul
if errorlevel 1 (
    python "%~dp0upgrade_launcher.py" %*
) else (
    py -3 "%~dp0upgrade_launcher.py" %*
)
set "RESULT=%ERRORLEVEL%"
pause
exit /b %RESULT%
