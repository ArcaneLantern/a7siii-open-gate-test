@echo off
rem SPDX-License-Identifier: GPL-3.0-only. Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
set "VERSION=1.0"
title A7S III Big 6 Home Screen - kit %VERSION%
rem A7S III (firmware 5.01): Sony's HOME function on the movie custom keys, so a key opens the Big 6 Home Screen (big6_s3_v1, step G37).
rem Then MENU > Setup > Custom Key (movie), a key other than C3 > HOME. Built and emulated (30/30 on the A7S III's own firmware); NOT RUN ON AN A7S III yet.
rem WRITES into the camera's memory (one step), standalone or on top of an open-gate state. A battery pull (10 seconds) or the power switch returns it to stock.
cd /d "%~dp0"
echo ==== A7S III Big 6 Home Screen, kit %VERSION% ====
echo A7S III open gate test kit %VERSION% (build 0a87f0ef7f662a9f6288584e93f0d6e8) - Copyright (C) 2026 Arcane Lantern, https://github.com/ArcaneLantern
echo GPL-3.0-only with additional terms (see NOTICE). No warranty: patching a camera is at your own risk.
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\s3_apply.py" --big6-only %*
echo.
echo (A7S III Big 6 Home Screen, kit %VERSION%, finished)
pause
