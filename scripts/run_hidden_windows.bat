@echo off
setlocal
cd /d "%~dp0.."
set "STOBR_HIDDEN=1"
set "PYTHONUTF8=1"
if not exist ".updates" mkdir ".updates"
call run_windows.bat >> ".updates\server.log" 2>&1
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" start "" notepad.exe ".updates\server.log"
exit /b %RESULT%
