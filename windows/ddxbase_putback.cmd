@echo off
rem A7S III (firmware 5.01): put back the open-gate dead/hot-pixel fix (ddxbase_s3_v1). Restores the commit word first (b17), then zeroes the cave (a17).
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\s3_apply.py" ddxbase-putback %*
echo.
pause
