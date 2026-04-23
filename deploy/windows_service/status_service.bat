@echo off
setlocal

set "SERVICE_NAME=VisualDashboard"

sc query "%SERVICE_NAME%"
pause
