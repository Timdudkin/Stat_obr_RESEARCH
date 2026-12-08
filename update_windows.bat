@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run run_windows.bat first, then close the server.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" update_manager.py update %*
pause
