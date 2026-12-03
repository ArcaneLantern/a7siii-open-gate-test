@echo off
rem A7S III (firmware 5.01): enable Animal Eye AF in video (A16, A19; emulated, NOT RUN on a camera yet).
rem WRITES into the camera's memory (not firmware, not settings). Dial on stills. A cold boot (battery out for 10 seconds) returns it to stock.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\s3_apply.py" animal-eye-af %*
echo.
pause
