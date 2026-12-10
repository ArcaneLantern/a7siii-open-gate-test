@echo off
rem A7S III (firmware 5.01): read-only check (d43) for De-Squeeze AF box fix (desqueeze_af_s3_v1). OFFLINE-EMULATED ONLY - NOT YET RUN ON PHYSICAL HARDWARE.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\s3_apply.py" desqueeze-af-check %*
echo.
pause
