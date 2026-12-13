@echo off
rem SPDX-License-Identifier: GPL-3.0-only. Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
rem (2026-12-13, 29.97p contribution, based on Arcane Lantern's work, https://github.com/ArcaneLantern.)
rem The put back steps (F20, T6): built and emulated, NOT RUN ON A CAMERA YET (the tester put back by a battery pull).
set "VERSION=1.0"
title A7S III open gate 4224x2816 29.97p put back - kit %VERSION%
rem A7S III (firmware 5.01): put the 4224x2816 29.97p state back to stock (press C3 until the screen is at 3:2 first; F20 and T6 go before the 4224x2816 state's put back). After the 300 Mbps apply use open_gate_putback_4224x2816_30p_300mbps.
rem WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock.
cd /d "%~dp0"
echo ==== A7S III open gate 4224x2816 29.97p put back, kit %VERSION% ====
echo A7S III open gate test kit %VERSION% (build 0a87f0ef7f662a9f6288584e93f0d6e8) - Copyright (C) 2026 Arcane Lantern, https://github.com/ArcaneLantern
echo GPL-3.0-only with additional terms (see NOTICE). No warranty: patching a camera is at your own risk.
echo The put back steps (F20, T6): built and emulated, NOT RUN ON A CAMERA YET (the tester put back by a battery pull).
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\s3_apply.py" putback4224_30 %*
echo.
echo (A7S III open gate 4224x2816 29.97p put back, kit %VERSION%, finished)
pause
