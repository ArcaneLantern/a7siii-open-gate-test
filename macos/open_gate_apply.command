#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only. Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
# A7S III (firmware 5.01): apply the default state: 3840x2560 open gate, the screen at 3:2 and the C3 preview cycle (five steps, then one read-only session).
# WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock; on the tester's camera the power switch did too.
VERSION="1.0"
export KIT_LAUNCHER="A7S III open gate 3840x2560" KIT_VERSION="$VERSION"
printf '\033]0;%s\007' "A7S III open gate 3840x2560 - kit $VERSION"
echo "==== A7S III open gate 3840x2560, kit $VERSION ===="
echo "A7S III open gate test kit $VERSION (build 0a87f0ef7f662a9f6288584e93f0d6e8) - Copyright (C) 2026 Arcane Lantern, https://github.com/ArcaneLantern"
echo "GPL-3.0-only with additional terms (see NOTICE). No warranty: patching a camera is at your own risk."
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply apply "$@"
