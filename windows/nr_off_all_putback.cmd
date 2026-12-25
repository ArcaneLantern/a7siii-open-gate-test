@echo off
rem SPDX-License-Identifier: GPL-3.0-only. Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
set "VERSION=1.2"
title A7S III NR off all put back - kit %VERSION%
rem A7S III (firmware 5.01): put spatial NR and high-ISO LIM28 limiter back to stock (Z17), then the temporal switch that kits before 1.1 set (V17).
rem WRITES into the camera's memory (not firmware). A cold boot (battery out for 10 seconds) returns the spatial part to stock.
rem V17 puts back a switch that the camera SAVES: taking the battery out does not undo it. Afterwards follow the saving steps it prints.
cd /d "%~dp0"
echo ==== A7S III NR off all put back, kit %VERSION% ====
echo A7S III open gate test kit %VERSION% (build 0a87f0ef7f662a9f6288584e93f0d6e8) - Copyright (C) 2026 Arcane Lantern, https://github.com/ArcaneLantern
echo GPL-3.0-only with additional terms (see NOTICE). No warranty: patching a camera is at your own risk.
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\s3_apply.py" nr-putback --nr-off --lim28-off %*
echo.
echo (A7S III NR off all put back, kit %VERSION%, finished)
pause
