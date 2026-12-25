#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only. Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
# A7S III (firmware 5.01): clear the temporal noise reduction switch that the noise reduction steps of kits before 1.1 (and the phone app) left behind (V17).
# It writes the camera's own 0 only if the byte reads 1; otherwise it says NOTHING TO DO. Emulated only.
# The camera SAVES this switch: taking the battery out does not undo it. Afterwards follow the saving steps it prints.
VERSION="1.2"
export KIT_LAUNCHER="A7S III clear the saved temporal NR setting" KIT_VERSION="$VERSION"
printf '\033]0;%s\007' "A7S III clear the saved temporal NR setting - kit $VERSION"
echo "==== A7S III clear the saved temporal NR setting, kit $VERSION ===="
echo "A7S III open gate test kit $VERSION (build 0a87f0ef7f662a9f6288584e93f0d6e8) - Copyright (C) 2026 Arcane Lantern, https://github.com/ArcaneLantern"
echo "GPL-3.0-only with additional terms (see NOTICE). No warranty: patching a camera is at your own risk."
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply clear-temporal-nr-setting "$@"
