@echo off
rem A7S III (firmware 5.01): card-speed check off for movie recording (cardspeed_off_s3_v1: 2 NOPs in libmpr.so RateCheck::GetMediaTransferRateInh).
rem OFFLINE-EMULATED ONLY (NOT yet run on a physical A7S III 5.01; port of hardware-proven ZV-E1 #32 / FX30 step).
rem WRITES into the camera's memory (not firmware, not settings). Independent of open-gate states. Has its own read-only check (F18) first.
rem Risk: if a card cannot keep up, recording stops and the clip can be lost. Put back with cardspeed_putback or a 10-second cold boot.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\s3_apply.py" cardspeed %*
echo.
pause
