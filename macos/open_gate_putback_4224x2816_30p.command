#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only. Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
# (2026-12-13, 29.97p contribution, based on Arcane Lantern's work, https://github.com/ArcaneLantern.)
# The put back steps (F20, T6): built and emulated, NOT RUN ON A CAMERA YET (the tester put back by a battery pull).
# A7S III (firmware 5.01): put the 4224x2816 29.97p state back to stock (press C3 until the screen is at 3:2 first; F20 and T6 go before the 4224x2816 state's put back). After the 300 Mbps apply use open_gate_putback_4224x2816_30p_300mbps.
# WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock.
VERSION="1.0"
export KIT_LAUNCHER="A7S III open gate 4224x2816 29.97p put back" KIT_VERSION="$VERSION"
printf '\033]0;%s\007' "A7S III open gate 4224x2816 29.97p put back - kit $VERSION"
echo "==== A7S III open gate 4224x2816 29.97p put back, kit $VERSION ===="
echo "A7S III open gate test kit $VERSION (build 0a87f0ef7f662a9f6288584e93f0d6e8) - Copyright (C) 2026 Arcane Lantern, https://github.com/ArcaneLantern"
echo "GPL-3.0-only with additional terms (see NOTICE). No warranty: patching a camera is at your own risk."
echo "The put back steps (F20, T6): built and emulated, NOT RUN ON A CAMERA YET (the tester put back by a battery pull)."
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply putback4224_30 "$@"
