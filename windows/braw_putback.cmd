@echo off
rem SPDX-License-Identifier: GPL-3.0-only. Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
set "VERSION=1.0-braw1"
title A7S III Blackmagic RAW metadata put back - kit %VERSION%
rem A7S III (firmware 5.01): put back the Blackmagic RAW metadata hooks (brawhooks_s3_v1, step M17); the unused code stays until power-off.
rem WRITES into the camera's memory (three words). A battery pull (10 seconds) or the power switch also returns it to stock.
cd /d "%~dp0"
echo ==== A7S III Blackmagic RAW metadata put back, kit %VERSION% ====
echo A7S III open gate test kit %VERSION% (build 0a87f0ef7f662a9f6288584e93f0d6e8) - Copyright (C) 2026 Arcane Lantern, https://github.com/ArcaneLantern
echo GPL-3.0-only with additional terms (see NOTICE). No warranty: patching a camera is at your own risk.
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\s3_apply.py" braw-putback %*
echo.
echo (A7S III Blackmagic RAW metadata put back, kit %VERSION%, finished)
pause
