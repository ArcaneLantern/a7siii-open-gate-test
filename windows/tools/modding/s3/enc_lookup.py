# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 mlafx
# Based on Arcane Lantern's work, https://github.com/ArcaneLantern (A7S III open gate test kit); see NOTICE.
# (2026-12-13, 29.97p contribution)
# Re-implements av-cam.bin 5.01's encoder descriptor lookup (file offset 0x21fc6c): a linear search over the 689 descriptors at
# 0x38d968 (0x90 bytes each) for the first whose fields +0x0 (codec), +0x8 (frame-rate code), +0xc, +0x10 (quality class), +0x14 (chroma),
# +0x18 (bit depth), width +0x7e and height +0x80 equal the request's. The request-dependent extras (+0x4 limit, +0x24, the +0x40 exclusion
# list, start index 0 or 3) are kept as parameters. Reads the firmware file only. Used by gen_ogfile30.py, gen_ogfile4224_30.py and
# rules4224.py; run on its own (macos/.venv/bin/python -I -B windows/tools/modding/s3/enc_lookup.py) it checks itself against
# ogfile2560_hs_s_s3_v2's 29 descriptors.
import json
import struct
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fw_s3_501 as FW  # noqa: E402

AV = FW.fw_path("av-cam.bin")
DES = FW.DESIGNS / "ogfile2560_hs_s_s3_v2.json"
T, STRIDE, N = 0x38d968, 0x90, 0x2b1
RATE = {0: "59.94p", 1: "50p", 2: "29.97p", 3: "25p", 5: "23.98p", 6: "119.88p", 8: "100p"}
d = FW.fw_bytes("av-cam.bin")


def rec(i):
    r = d[T + i * STRIDE:T + (i + 1) * STRIDE]
    u = lambda o: struct.unpack_from("<I", r, o)[0]
    return {"i": i, "codec": u(0), "f4": u(4), "rate": u(8), "fc": u(0xc), "qc": u(0x10), "chroma": u(0x14), "depth": u(0x18),
            "f24": u(0x24), "key": u(0x28), "w": struct.unpack_from("<H", r, 0x7e)[0], "h": struct.unpack_from("<H", r, 0x80)[0],
            "excl": tuple(u(0x40 + 4 * k) for k in range(7)), "height_off": T + i * STRIDE + 0x80}


ALL = [rec(i) for i in range(N)]
MATCH = ("codec", "rate", "fc", "qc", "chroma", "depth", "w", "h")


def lookup(req, start=3):
    """First descriptor from `start` whose match fields equal req's (the +0x4 / +0x24 / exclusion tests are not applied)."""
    for r in ALL[start:]:
        # 0x21fe50..: for an ordinary recording (request +0x1c == 0, the +0x88/+0x8c case that takes the 0x21fea4 exit) a descriptor
        # whose +0x4 is not 0 is skipped (that is why #141, not #140, answers XAVC S 4K 4:2:2 10-bit 23.98p in ogfile2560_hs_s_s3_v2)
        if all(r[k] == req[k] for k in MATCH) and r["f4"] == 0:
            return r
    return None


def answering(w, h, rates, start=3):
    """Every descriptor that is the first answer to some request of this size at these rates."""
    reqs = {tuple(r[k] for k in MATCH) for r in ALL if r["w"] == w and r["h"] == h and r["rate"] in rates}
    out = {}
    for t in sorted(reqs):
        a = lookup(dict(zip(MATCH, t)), start)
        out[t] = a
    return out


if __name__ == "__main__":
    des = json.loads(DES.read_text())
    want = sorted(x["descriptor"] for x in des["descriptors"])
    # XAVC HS 4K is 10-bit only: HEVC 8-bit first answers are left out, as gen_ogfile30.py and rules4224.py do
    got = sorted({a["i"] for a in answering(3840, 2160, (3, 5)).values()
                  if a and a["codec"] in (4, 14) and not (a["codec"] == 14 and a["depth"] == 0)})
    print("model, 23.98p + 25p first answers (HEVC 8-bit left out):", len(got), "| design:", len(want), "| equal:", got == want)
    if got != want:
        print("  only model:", sorted(set(got) - set(want)), " only design:", sorted(set(want) - set(got)))
    # every descriptor, also non-first ones, at those rates
    dup = defaultdict(list)
    for r in ALL:
        if r["w"] == 3840 and r["h"] == 2160 and r["rate"] in (3, 5):
            dup[tuple(r[k] for k in MATCH)].append(r["i"])
    print("requests with more than one candidate:", {k: v for k, v in dup.items() if len(v) > 1})
    a30 = {t: a for t, a in answering(3840, 2160, (2,)).items() if a and a["codec"] in (4, 14)}
    print("29.97p first answers (XAVC S 4K / XAVC HS 4K):", len(a30))
    for t, a in a30.items():
        print("  #%3d codec %2d qc %2d chroma %d depth %d key %6d excl %s" % (a["i"], a["codec"], a["qc"], a["chroma"], a["depth"], a["key"], a["excl"]))
