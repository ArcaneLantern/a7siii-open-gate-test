#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only. Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
# (2026-12-13, 29.97p contribution, based on Arcane Lantern's work, https://github.com/ArcaneLantern.)
# --no-meta at 29.97p (J19 with F19): built and emulated, NOT RUN ON A CAMERA YET.
# A7S III (firmware 5.01): apply the 4224x2816 state at 29.97p without the MP4 header size (J19, F19; headers stay 3840x2160; NOT RUN ON A CAMERA YET; camera set to 4K 30p (29.97p), NTSC). Put back with open_gate_putback_4224x2816_30p.
# WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock.
VERSION="1.0"
export KIT_LAUNCHER="A7S III open gate 4224x2816 29.97p no meta (not run)" KIT_VERSION="$VERSION"
printf '\033]0;%s\007' "A7S III open gate 4224x2816 29.97p no meta (not run) - kit $VERSION"
echo "==== A7S III open gate 4224x2816 29.97p no meta (not run), kit $VERSION ===="
echo "A7S III open gate test kit $VERSION (build 0a87f0ef7f662a9f6288584e93f0d6e8) - Copyright (C) 2026 Arcane Lantern, https://github.com/ArcaneLantern"
echo "GPL-3.0-only with additional terms (see NOTICE). No warranty: patching a camera is at your own risk."
echo "--no-meta at 29.97p (J19 with F19): built and emulated, NOT RUN ON A CAMERA YET."
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply apply4224_30 --no-meta "$@"
