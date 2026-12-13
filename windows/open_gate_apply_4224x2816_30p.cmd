@echo off
rem SPDX-License-Identifier: GPL-3.0-only. Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
rem (2026-12-13, 29.97p contribution, based on Arcane Lantern's work, https://github.com/ArcaneLantern.)
rem Ran on one A7S III 5.01, NTSC (2026-12-13): XAVC S 4K 4:2:2 10-bit, 4224x2816 at 29.97p. XAVC HS 4K at 29.97p: NOT RUN ON A CAMERA YET.
set "VERSION=1.0"
title A7S III open gate 4224x2816 29.97p - kit %VERSION%
rem A7S III (firmware 5.01): apply the 4224x2816 state at 29.97p (camera set to 4K 30p (29.97p), NTSC): the central 4224x2816 of the sensor pixel for pixel for drive mode 0x820, the screen at 3:2 and the C3 preview cycle (eight steps, then one read-only session). Put back with open_gate_putback_4224x2816_30p.
rem WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock.
cd /d "%~dp0"
echo ==== A7S III open gate 4224x2816 29.97p, kit %VERSION% ====
echo A7S III open gate test kit %VERSION% (build 0a87f0ef7f662a9f6288584e93f0d6e8) - Copyright (C) 2026 Arcane Lantern, https://github.com/ArcaneLantern
echo GPL-3.0-only with additional terms (see NOTICE). No warranty: patching a camera is at your own risk.
echo Ran on one A7S III 5.01, NTSC (2026-12-13): XAVC S 4K 4:2:2 10-bit, 4224x2816 at 29.97p. XAVC HS 4K at 29.97p: NOT RUN ON A CAMERA YET.
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\s3_apply.py" apply4224_30 %*
echo.
echo (A7S III open gate 4224x2816 29.97p, kit %VERSION%, finished)
pause
