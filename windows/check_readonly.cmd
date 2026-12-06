@echo off
rem SPDX-License-Identifier: GPL-3.0-only. Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
set "VERSION=1.0"
title A7S III read-only check - kit %VERSION%
rem A7S III (firmware 5.01): read-only check of the open-gate sites. Verdict READY / NOT READY.
rem READ-ONLY: nothing in the camera's memory or settings is changed. Extra options are passed on, e.g.  --dry-run  --selftest
cd /d "%~dp0"
echo ==== A7S III read-only check, kit %VERSION% ====
echo A7S III open gate test kit %VERSION% (build 0a87f0ef7f662a9f6288584e93f0d6e8) - Copyright (C) 2026 Arcane Lantern, https://github.com/ArcaneLantern
echo GPL-3.0-only with additional terms (see NOTICE). No warranty: patching a camera is at your own risk.
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
set /p FWV=Firmware version shown in the camera's menu (Setup, Version), e.g. 5.01:
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\s3_run.py" check --go --firmware-shown %FWV% %*
echo.
echo The results are in windows\camera_private (newest folder). Zip that folder and send it back.
echo (A7S III read-only check, kit %VERSION%, finished)
pause
