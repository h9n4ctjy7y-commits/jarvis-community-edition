@echo off
setlocal
cd /d "%~dp0"
python -c "import sys; raise SystemExit(not ((3, 11) <= sys.version_info[:2] <= (3, 13)))" >nul 2>&1
if errorlevel 1 goto python_missing
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -m community --demo-check
if errorlevel 1 goto failed
echo Installation ready. Double-click start.bat.
if /i not "%~1"=="--no-pause" pause
exit /b 0
:python_missing
echo Install Python 3.11 to 3.13 and add it to PATH, then run install.bat again.
goto wait_failed
:failed
echo Setup failed. Review the error above. See Installation in README.md.
:wait_failed
if /i not "%~1"=="--no-pause" pause
exit /b 1
