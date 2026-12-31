@echo off
rem A7S III (firmware 5.01): put HEVC All-Intra XAVC S-I 4K (Q20) back to stock.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\s3_apply.py" sihevc-putback %*
echo.
pause
