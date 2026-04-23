@echo off
setlocal

set "SERVICE_NAME=VisualDashboard"

net session >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Please run this script as Administrator.
  pause
  exit /b 1
)

net start "%SERVICE_NAME%"
pause
