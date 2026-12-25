@echo off
rem SPDX-License-Identifier: GPL-3.0-only. Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
set "VERSION=1.2"
title A7S III clear the saved temporal NR setting - kit %VERSION%
rem A7S III (firmware 5.01): clear the temporal noise reduction switch that the noise reduction steps of kits before 1.1 (and the phone app) left behind (V17).
rem It writes the camera's own 0 only if the byte reads 1; otherwise it says NOTHING TO DO. Emulated only.
rem The camera SAVES this switch: taking the battery out does not undo it. Afterwards follow the saving steps it prints.
cd /d "%~dp0"
echo ==== A7S III clear the saved temporal NR setting, kit %VERSION% ====
echo A7S III open gate test kit %VERSION% (build 0a87f0ef7f662a9f6288584e93f0d6e8) - Copyright (C) 2026 Arcane Lantern, https://github.com/ArcaneLantern
echo GPL-3.0-only with additional terms (see NOTICE). No warranty: patching a camera is at your own risk.
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\s3_apply.py" clear-temporal-nr-setting %*
echo.
echo (A7S III clear the saved temporal NR setting, kit %VERSION%, finished)
pause
