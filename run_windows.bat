@echo off
setlocal
cd /d "%~dp0"
echo ============================================
echo      STAT_OBR NEXT - RESEARCH LAB
echo ============================================
where py >nul 2>nul
if %ERRORLEVEL%==0 (set "PY=py -3") else (set "PY=python")
if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment...
    %PY% -m venv .venv
    if errorlevel 1 (
        echo Failed to create venv
        if not "%STOBR_HIDDEN%"=="1" pause
        exit /b 1
    )
)
call ".venv\Scripts\activate.bat"
if not exist ".venv\.statobr-ready" (
    echo Installing Python dependencies...
    python -m pip install -r backend\requirements.txt
    if errorlevel 1 (
        echo Dependency setup failed.
        if not "%STOBR_HIDDEN%"=="1" pause
        exit /b 1
    )
    echo ready> ".venv\.statobr-ready"
)
echo Starting local server on http://127.0.0.1:8765
start "" "http://127.0.0.1:8765"
python run.py %*
set "RESULT=%ERRORLEVEL%"
if not "%STOBR_HIDDEN%"=="1" pause
exit /b %RESULT%
