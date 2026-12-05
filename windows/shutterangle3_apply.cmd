@echo off
rem A7S III (firmware 5.01): Shutter Angle 3 (shutterangle3_s3_v1). OFFLINE-EMULATED ONLY — NOT YET RUN ON PHYSICAL HARDWARE.
rem WRITES into the camera's memory (not firmware, not settings). Read-only check (u36) first, then cave + 14 hooks (u37).
rem Put back with shutterangle3_putback or a 10-second battery pull.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\s3_apply.py" shutterangle3 %*
echo.
pause
