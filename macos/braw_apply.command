#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only. Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
# A7S III (firmware 5.01): Blackmagic RAW metadata to a Video Assist 12G HDR (3.22+), as an FX3 sends it (brawmeta_s3_v1, step M16).
# EXPERIMENTAL: built and emulated, NOT RUN ON A CAMERA OR WITH A VIDEO ASSIST. New coprocessor code (536 words), then three hooks.
# Apply with the HDMI cable unplugged, then plug in. Put back with braw_putback; a battery pull (10 seconds) or the power switch returns it to stock.
VERSION="1.0-braw1"
export KIT_LAUNCHER="A7S III Blackmagic RAW metadata apply" KIT_VERSION="$VERSION"
printf '\033]0;%s\007' "A7S III Blackmagic RAW metadata apply - kit $VERSION"
echo "==== A7S III Blackmagic RAW metadata apply, kit $VERSION ===="
echo "A7S III open gate test kit $VERSION (build 0a87f0ef7f662a9f6288584e93f0d6e8) - Copyright (C) 2026 Arcane Lantern, https://github.com/ArcaneLantern"
echo "GPL-3.0-only with additional terms (see NOTICE). No warranty: patching a camera is at your own risk."
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply braw "$@"
