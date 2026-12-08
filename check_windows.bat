@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Please run run_windows.bat first.
 pause
 exit /b 1
)
call ".venv\Scripts\activate.bat"
python -m pip install -r backend\requirements-dev.txt
if errorlevel 1 (echo Dependencies not installed & pause & exit /b 1)
cd backend
python -m pytest -q
set EXIT_CODE=%ERRORLEVEL%
cd ..
echo Tests exit code: %EXIT_CODE%
pause
exit /b %EXIT_CODE%
