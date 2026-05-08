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
  echo Put nssm.exe in one of these locations:
  echo   %PROJECT_DIR%\tools\nssm\nssm.exe
  echo   %SCRIPT_DIR%nssm.exe
  pause
  exit /b 1
)

for /f "delims=" %%P in ('where python 2^>nul') do (
  set "PYTHON_EXE=%%P"
  goto :found_python
)

echo [ERROR] Python was not found in PATH.
pause
exit /b 1

:found_python

if not exist "%PROJECT_DIR%\logs" mkdir "%PROJECT_DIR%\logs"

net session >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Please run this script as Administrator.
  pause
  exit /b 1
)

"%NSSM_EXE%" status "%SERVICE_NAME%" >nul 2>&1
if not errorlevel 1 (
  echo [INFO] Service "%SERVICE_NAME%" already exists. Updating settings...
) else (
  "%NSSM_EXE%" install "%SERVICE_NAME%" "%PYTHON_EXE%" "%PROJECT_DIR%\main.py"
  if errorlevel 1 (
    echo [ERROR] Failed to install service.
    pause
    exit /b 1
  )
)

"%NSSM_EXE%" set "%SERVICE_NAME%" AppDirectory "%PROJECT_DIR%"
"%NSSM_EXE%" set "%SERVICE_NAME%" AppPath "%PYTHON_EXE%"
"%NSSM_EXE%" set "%SERVICE_NAME%" AppParameters "%PROJECT_DIR%\main.py"
"%NSSM_EXE%" set "%SERVICE_NAME%" AppStdout "%PROJECT_DIR%\logs\server.log"
"%NSSM_EXE%" set "%SERVICE_NAME%" AppStderr "%PROJECT_DIR%\logs\error.log"
"%NSSM_EXE%" set "%SERVICE_NAME%" AppRotateFiles 1
"%NSSM_EXE%" set "%SERVICE_NAME%" AppRotateOnline 1
"%NSSM_EXE%" set "%SERVICE_NAME%" AppRotateBytes 10485760
"%NSSM_EXE%" set "%SERVICE_NAME%" AppEnvironmentExtra PYTHONUNBUFFERED=1
"%NSSM_EXE%" set "%SERVICE_NAME%" Start SERVICE_AUTO_START
"%NSSM_EXE%" set "%SERVICE_NAME%" AppStopMethodConsole 15000

echo [OK] Service "%SERVICE_NAME%" is installed.
echo Project: %PROJECT_DIR%
echo Python:  %PYTHON_EXE%
echo Logs:    %PROJECT_DIR%\logs
pause
