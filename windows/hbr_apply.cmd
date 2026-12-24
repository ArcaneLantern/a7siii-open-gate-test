@echo off
rem A7S III (firmware 5.01): apply higher bitrates (200/300 Mbps for 40 4K Long-GOP profiles, G19; offline-emulated only, NOT yet run on physical A7S III hardware).
rem Works standalone or with 3840x2560 open gate (L19). Use a fast card (V60/V90 or CFexpress).
rem WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\s3_apply.py" hbr %*
echo.
pause
