@echo off
rem A7S III (firmware 5.01): put back Shutter Angle 3 (shutterangle3_s3_v1, u38). Restores 14 hooks first, then zeroes cave.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\s3_apply.py" shutterangle3-putback %*
echo.
pause
