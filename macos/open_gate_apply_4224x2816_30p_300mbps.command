#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only. Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
# (2026-12-13, 29.97p contribution, based on Arcane Lantern's work, https://github.com/ArcaneLantern.)
# 300 Mbps at 29.97p (R19 with W19): built and emulated, NOT RUN ON A CAMERA YET.
# A7S III (firmware 5.01): apply the 4224x2816 state at 29.97p with the 100M record settings at 300 Mbps (R19, W19; NOT RUN ON A CAMERA YET; camera set to 4K 30p (29.97p), NTSC). Put back with open_gate_putback_4224x2816_30p_300mbps.
# WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock.
VERSION="1.0"
export KIT_LAUNCHER="A7S III open gate 4224x2816 29.97p 300 Mbps (not run)" KIT_VERSION="$VERSION"
printf '\033]0;%s\007' "A7S III open gate 4224x2816 29.97p 300 Mbps (not run) - kit $VERSION"
echo "==== A7S III open gate 4224x2816 29.97p 300 Mbps (not run), kit $VERSION ===="
echo "A7S III open gate test kit $VERSION (build 0a87f0ef7f662a9f6288584e93f0d6e8) - Copyright (C) 2026 Arcane Lantern, https://github.com/ArcaneLantern"
echo "GPL-3.0-only with additional terms (see NOTICE). No warranty: patching a camera is at your own risk."
echo "300 Mbps at 29.97p (R19 with W19): built and emulated, NOT RUN ON A CAMERA YET."
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply apply4224_30 --rate300 "$@"
