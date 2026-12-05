@echo off
rem A7S III (ILCE-7SM3, firmware 5.01): unlock Focus Magnifier while Bright Monitoring is active (appFw.so, volatile RAM only).
rem Offline-emulated only (not yet tested on physical hardware). Cold boot (battery out 10s) restores stock.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\s3_apply.py" brightmag %*
echo.
pause
