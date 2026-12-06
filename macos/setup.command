#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only. Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
# Creates macos/.venv with the packages the launchers need (pyusb, pycryptodomex, and libusb-package, which brings
# libusb itself, so no Homebrew is needed). Needs Python 3.9 or later.
VERSION="1.0"
export KIT_LAUNCHER="A7S III setup" KIT_VERSION="$VERSION"
printf '\033]0;%s\007' "A7S III setup - kit $VERSION"
echo "==== A7S III setup, kit $VERSION ===="
echo "A7S III open gate test kit $VERSION (build 0a87f0ef7f662a9f6288584e93f0d6e8) - Copyright (C) 2026 Arcane Lantern, https://github.com/ArcaneLantern"
echo "GPL-3.0-only with additional terms (see NOTICE). No warranty: patching a camera is at your own risk."
cd "$(dirname "$0")" || exit 1
close() { echo; read -r -p "Press Return to close. "; exit "$1"; }
if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null; then
  echo "Python 3.9 or later not found. Install it from python.org, or the Xcode Command Line Tools"
  echo "(run: xcode-select --install), then run this again."
  close 1
fi
python3 -m venv .venv || close 1
.venv/bin/python -m pip install --upgrade pip || close 1
.venv/bin/python -m pip install -r requirements.txt || close 1
echo
echo "Done. No driver is needed on macOS: the launchers ask for your password instead, see README.md."
echo "(A7S III setup, kit $VERSION, finished)"
close 0
