#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only. Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
# (2026-12-13, 29.97p contribution, based on Arcane Lantern's work, https://github.com/ArcaneLantern.)
# Ran on one A7S III 5.01, NTSC (2026-12-13): XAVC S 4K 4:2:2 10-bit, 4224x2816 at 29.97p. XAVC HS 4K at 29.97p: NOT RUN ON A CAMERA YET.
# A7S III (firmware 5.01): apply the 4224x2816 state at 29.97p (camera set to 4K 30p (29.97p), NTSC): the central 4224x2816 of the sensor pixel for pixel for drive mode 0x820, the screen at 3:2 and the C3 preview cycle (eight steps, then one read-only session). Put back with open_gate_putback_4224x2816_30p.
# WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock.
VERSION="1.0"
export KIT_LAUNCHER="A7S III open gate 4224x2816 29.97p" KIT_VERSION="$VERSION"
printf '\033]0;%s\007' "A7S III open gate 4224x2816 29.97p - kit $VERSION"
echo "==== A7S III open gate 4224x2816 29.97p, kit $VERSION ===="
echo "A7S III open gate test kit $VERSION (build 0a87f0ef7f662a9f6288584e93f0d6e8) - Copyright (C) 2026 Arcane Lantern, https://github.com/ArcaneLantern"
echo "GPL-3.0-only with additional terms (see NOTICE). No warranty: patching a camera is at your own risk."
echo "Ran on one A7S III 5.01, NTSC (2026-12-13): XAVC S 4K 4:2:2 10-bit, 4224x2816 at 29.97p. XAVC HS 4K at 29.97p: NOT RUN ON A CAMERA YET."
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply apply4224_30 "$@"
