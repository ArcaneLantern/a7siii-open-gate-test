#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only. Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
# A7S III (firmware 5.01): Sony's HOME function on the movie custom keys, so a key opens the Big 6 Home Screen (big6_s3_v1, step G37).
# Then MENU > Setup > Custom Key (movie), a key other than C3 > HOME. Built and emulated (30/30 on the A7S III's own firmware); NOT RUN ON AN A7S III yet.
# WRITES into the camera's memory (one step), standalone or on top of an open-gate state. A battery pull (10 seconds) or the power switch returns it to stock.
VERSION="1.0"
export KIT_LAUNCHER="A7S III Big 6 Home Screen" KIT_VERSION="$VERSION"
printf '\033]0;%s\007' "A7S III Big 6 Home Screen - kit $VERSION"
echo "==== A7S III Big 6 Home Screen, kit $VERSION ===="
echo "A7S III open gate test kit $VERSION (build 0a87f0ef7f662a9f6288584e93f0d6e8) - Copyright (C) 2026 Arcane Lantern, https://github.com/ArcaneLantern"
echo "GPL-3.0-only with additional terms (see NOTICE). No warranty: patching a camera is at your own risk."
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply --big6-only "$@"
