@echo off
setlocal

set "SERVICE_NAME=VisualDashboard"
set "SCRIPT_DIR=%~dp0"

pushd "%SCRIPT_DIR%..\.." >nul
set "PROJECT_DIR=%CD%"
popd >nul

set "NSSM_EXE=%PROJECT_DIR%\tools\nssm\nssm.exe"
if exist "%SCRIPT_DIR%nssm.exe" set "NSSM_EXE=%SCRIPT_DIR%nssm.exe"

if not exist "%NSSM_EXE%" (
  echo [ERROR] nssm.exe was not found.
  pause
  exit /b 1
)

net session >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Please run this script as Administrator.
  pause
  exit /b 1
)

net stop "%SERVICE_NAME%" >nul 2>&1
"%NSSM_EXE%" remove "%SERVICE_NAME%" confirm
pause
