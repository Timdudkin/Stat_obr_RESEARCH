@echo off
setlocal
cd /d "%~dp0"
where git >nul 2>&1
if errorlevel 1 (
    echo Git is required: https://git-scm.com/downloads
    pause
    exit /b 1
)
where gh >nul 2>&1
if errorlevel 1 (
    echo GitHub CLI is required: https://cli.github.com/
    pause
    exit /b 1
)
echo Publishing to Timdudkin/Stat_obr_RESEARCH...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\publish.ps1"
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" (
    echo Publication did not complete. Review the error above.
) else (
    echo Push completed. Check GitHub Actions for release build status.
)
pause
exit /b %RESULT%
