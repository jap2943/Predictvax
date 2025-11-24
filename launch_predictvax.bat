@echo off
REM Windows one-click launcher for PredictVax
SETLOCAL ENABLEDELAYEDEXPANSION
set HERE=%~dp0
cd /d "%HERE%"

where python >nul 2>nul
if errorlevel 1 (
  echo Python not found on PATH. Please install Python 3.9+ and try again.
  pause
  exit /b 1
)

python "%HERE%\launch_predictvax.py"
