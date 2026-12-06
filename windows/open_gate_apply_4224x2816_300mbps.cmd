@echo off
rem SPDX-License-Identifier: GPL-3.0-only. Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
set "VERSION=1.0"
title A7S III open gate 4224x2816 300 Mbps - kit %VERSION%
rem A7S III (firmware 5.01): apply the 4224x2816 state with the 100M record settings at 300 Mbps (NOT RUN ON A CAMERA YET). Put back with open_gate_putback_4224x2816_300mbps.
rem WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock.
cd /d "%~dp0"
echo ==== A7S III open gate 4224x2816 300 Mbps, kit %VERSION% ====
echo A7S III open gate test kit %VERSION% (build 0a87f0ef7f662a9f6288584e93f0d6e8) - Copyright (C) 2026 Arcane Lantern, https://github.com/ArcaneLantern
echo GPL-3.0-only with additional terms (see NOTICE). No warranty: patching a camera is at your own risk.
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\s3_apply.py" apply4224 --rate300 %*
echo.
echo (A7S III open gate 4224x2816 300 Mbps, kit %VERSION%, finished)
pause
