@echo off
rem A7S III (firmware 5.01): scoped 3:2 NRT XML sidecar + Long-GOP AVC level fix (xml3x2_s3_v1).
rem OFFLINE-EMULATED ONLY (NOT yet run on a physical A7S III; identical mechanism hardware-proven on ZV-E1 2.02).
rem WRITES into the camera's memory (not firmware, not settings). Fixes M01.XML VideoLayout and Long-GOP AVC level for open-gate clips only; stock 1080p/720p/16:9 untouched.
rem Has its own read-only check (X36) first, then writes cave + AVC level + hook LAST (X37). Put back with xml3x2_putback or a 10-second battery pull.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\s3_apply.py" xml3x2 %*
echo.
pause
