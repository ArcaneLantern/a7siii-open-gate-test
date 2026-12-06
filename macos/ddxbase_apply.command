#!/bin/bash
# A7S III (firmware 5.01): open-gate dead/hot-pixel fix (ddxbase_s3_v1). OFFLINE-EMULATED ONLY (NOT yet run on a physical A7S III).
# WRITES into the camera's memory (not firmware, not settings). Redirects open-gate 0x8c0/0x28c0/0x820/0x2820 defect-pixel lookup to Sony's full-sensor 0x8000 BASE list.
# Has its own read-only check (B15) first, then atomic cave (E16) and single commit word (B16). Put back with ddxbase_putback or a 10-second battery pull.
VERSION="1.0"
export KIT_LAUNCHER="A7S III dead-hot-pixel fix apply" KIT_VERSION="$VERSION"
printf '\033]0;%s\007' "A7S III dead-hot-pixel fix apply - kit $VERSION"
echo "==== A7S III dead-hot-pixel fix apply, kit $VERSION ===="
echo "A7S III open gate test kit $VERSION (build 0a87f0ef7f662a9f6288584e93f0d6e8) - Copyright (C) 2026 Arcane Lantern, https://github.com/ArcaneLantern"
echo "GPL-3.0-only with additional terms (see NOTICE). No warranty: patching a camera is at your own risk."
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply ddxbase "$@"
