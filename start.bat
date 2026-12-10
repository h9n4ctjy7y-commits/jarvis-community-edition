@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run install.bat first.
  if "%~1"=="" pause
  exit /b 1
)
".venv\Scripts\python.exe" -m community %*
if errorlevel 1 (
  if "%~1"=="" pause
  exit /b 1
)
