# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 mlafx
# Based on Arcane Lantern's work, https://github.com/ArcaneLantern (A7S III open gate test kit); see NOTICE.
# (2026-12-13, 29.97p contribution)
"""The kit folders and the A7S III 5.01 firmware files that the 29.97p generators in this folder read.

Every path is relative to the repository. The firmware files are looked up, first match wins:
  A7S3_CPAPP_B                      (cpapp-b.bin only) the file itself
  A7S3_FW_DIR                       <dir>/<name>, <dir>/nflashaN/<path>, <dir>/nflashaN_unpacked/<path>
  windows/work/extracted/a7s3_501/0700_part_image/dev/nflashaN/<path>, .../nflashaN_unpacked/<path>   (as helper_s3/gen_s3_write.py)
and each one's SHA-256 must be the 5.01 file's. Nothing here talks to a camera.
"""
import functools
import hashlib
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]                   # the repository
WIN = ROOT / "windows"
DESIGNS = WIN / "tools/modding/designs"
CT6 = WIN / "tools/camera_tests/CT6_memory_read_check"
HELPER = CT6 / "helper"                                      # readcheck.c and its expected_*.h headers
HELPER_S3 = CT6 / "helper_s3"
REF = HELPER_S3 / "s3_reference.json"
EX = WIN / "work/extracted/a7s3_501/0700_part_image/dev"

# name: (partition, path inside it, SHA-256 of the 5.01 file)
FILES = {
    "cpapp-b.bin": ("nflasha8", "cpapp-b.bin", "63122fceaeed8934258dba414bb215e4fc48631860eb6537e1b0c84cbe5d6843"),
    "av-cam.bin": ("nflasha3", "av-cam.bin", "27b7ab03f0b7a3ad93329e19a9d6c873cc3b22253edc7b18b2821dca3675666b"),
    "libmpr.so": ("nflasha15", "lib/libmpr.so", "59ea134f5a40166379258126b7ff02c0b36b9846129b22b4cdc7faa52c927459"),
}
SHA256 = {name: f[2] for name, f in FILES.items()}


def fw_path(name):
    part, rel, _ = FILES[name]
    cands = []
    if name == "cpapp-b.bin" and os.environ.get("A7S3_CPAPP_B"):
        cands.append(Path(os.environ["A7S3_CPAPP_B"]))
    if os.environ.get("A7S3_FW_DIR"):
        d = Path(os.environ["A7S3_FW_DIR"])
        cands += [d / name, d / part / rel, d / (part + "_unpacked") / rel]
    cands += [EX / part / rel, EX / (part + "_unpacked") / rel]
    for c in cands:
        if c.is_file():
            return c
    raise SystemExit("A7S III 5.01 %s not found; set A7S3_FW_DIR%s (looked in %s)"
                     % (name, " or A7S3_CPAPP_B" if name == "cpapp-b.bin" else "", ", ".join(str(c) for c in cands)))


@functools.lru_cache(maxsize=None)
def fw_bytes(name):
    p = fw_path(name)
    data = p.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    if sha != SHA256[name]:
        raise SystemExit("%s: SHA-256 %s, not the 5.01 file's %s" % (p, sha, SHA256[name]))
    return data


def write_utf8_lf(path, text):
    with open(path, "w", encoding="utf8", newline="\n") as fh:
        fh.write(text)
