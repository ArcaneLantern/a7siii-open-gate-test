@echo off
rem A7S III (firmware 5.01): put back Anamorphic 1.7x ratio (anamorphic_17x_s3_v1). Restores hooks/SetDeSqueeze and zeroes cave (d48).
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\s3_apply.py" anamorphic-17x-putback %*
echo.
pause
