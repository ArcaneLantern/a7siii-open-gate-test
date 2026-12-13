# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 mlafx
# Based on Arcane Lantern's work, https://github.com/ArcaneLantern (A7S III open gate test kit); see NOTICE.
# (2026-12-13, 29.97p contribution) Rules module for the kit's encoder-side designs ogfile4224_s3_v1 (K19), ogfile4224nm_s3_v1 (J19)
# and ogfile4224r300_s3_v1 (R19); used by gen_ogfile4224r300_30.py.
#
# The rate-specific part of the 4224x2816 designs written as RULES, so that the kit's three designs can be reproduced from them at
# 23.98p/25p (proof of the rules) and the same rules can be run at 29.97p:
#   selection   first answers (enc_lookup.py, av-cam.bin 0x21fc6c model) to every 3840x2160 request at the given frame-rate codes,
#               XAVC S 4K (AVC, codec 4) and XAVC HS 4K (HEVC, codec 14), HEVC 8-bit left out (XAVC HS 4K is 10-bit only)
#   per descriptor  A1-desc +0x38 (0, 1 -> 2, 6) and +0x78 (UseCore 0 -> 2, the bytes between kept, raster -> 4224x2816)
#   per profile     A2-profile raster +0x04, +0x34, +0x8a (HEVC) / +0x8e (AVC); +0x4c 1.5 x width -> 6336 and rows for the first core
#                   +0x56 0 -> 1408 (the bytes between kept); A2-level +0x9e (HEVC) / +0xa7 (AVC) -> Level 6 (180 / 60)
#   r300 only       profiles whose bit rate (+0xac HEVC / +0xb0 AVC, shift and value: value << (shift + 6)) is 97.0 million or more:
#                   A2-rate bit rate, highest bit rate, stream buffer -> the figures of Sony's own 5760x3240 HEVC profiles
#                   (descriptors 464..472), and Level 6.1 (183 / 61) instead of Level 6
# Reads firmware files and kit designs only. Nothing here talks to a camera or a USB device.
import hashlib
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fw_s3_501 as FW  # noqa: E402
import enc_lookup as L  # noqa: E402

DES = FW.DESIGNS
AV_SHA = "27b7ab03f0b7a3ad93329e19a9d6c873cc3b22253edc7b18b2821dca3675666b"
LM_SHA = "59ea134f5a40166379258126b7ff02c0b36b9846129b22b4cdc7faa52c927459"
VA_BASE = 0xffffffc001000000
PROF_LO, PROF_HI = 0x3a0000, 0x3d1000
CODEC = {4: "XAVC S 4K (AVC)", 14: "XAVC HS 4K (HEVC)"}
RATE_NAME = {2: "29.97p", 3: "25p", 5: "23.98p"}
RASTER_OLD, RASTER_NEW = (3840, 2160), (4224, 2816)
RASTER3 = {14: 0x8a, 4: 0x8e}            # third raster copy of a profile
LEVEL_OFF = {14: 0x9e, 4: 0xa7}
LEVEL_OLD = {14: 150, 4: 51}
LEVEL6 = {14: 180, 4: 60}
LEVEL61 = {14: 183, 4: 61}
RATE_OFF = {14: 0xac, 4: 0xb0}            # three (shift, value) pairs: bit rate, highest bit rate, stream buffer
RATE_FIELDS = ("bit rate", "highest bit rate", "stream buffer")
R300_THRESHOLD = 97.0                     # millions, as the design names it ("each profile at 97 million or above")
SONY_5760 = range(464, 473)

av = L.d
assert hashlib.sha256(av).hexdigest() == AV_SHA, "av-cam.bin is not 5.01"
lm = FW.fw_bytes("libmpr.so")
assert hashlib.sha256(lm).hexdigest() == LM_SHA, "libmpr.so is not 5.01"
u16 = lambda o: struct.unpack_from("<H", av, o)[0]
u32 = lambda o: struct.unpack_from("<I", av, o)[0]


def load(name):
    d = json.loads((DES / f"{name}.json").read_text(encoding="utf8"))
    assert d["artifact_sha256"] == {"libmpr.so": LM_SHA, "av-cam.bin": AV_SHA}, name
    return d


def fmt(r):
    return "4:2:%d %d-bit" % (2 if r["chroma"] else 0, 10 if r["depth"] else 8)


def profiles_by_key():
    out = {}
    for b in range(PROF_LO + 0xf8, PROF_HI, 0x100):
        out.setdefault(u32(b + 0x20), []).append(b)
    return out


PROF_ALL = profiles_by_key()


def profile_of(r):
    """The single profile record of descriptor r: key at +0x20, and codec/rate/+0xc/qc/chroma/depth at +0x0/+0xc/+0x10/+0x14/+0x18/+0x1c
    equal to the descriptor's (as gen_ogfile30.py)."""
    hits = [b for b in PROF_ALL.get(r["key"], [])
            if (u32(b), u32(b + 0xc), u32(b + 0x10), u32(b + 0x14), u32(b + 0x18), u32(b + 0x1c))
            == (r["codec"], r["rate"], r["fc"], r["qc"], r["chroma"], r["depth"])]
    assert len(hits) == 1, (r["i"], r["key"], [hex(b) for b in hits])
    return hits[0]


def select(rates):
    ans = L.answering(3840, 2160, rates)
    return sorted({a["i"] for a in ans.values() if a and a["codec"] in (4, 14) and not (a["codec"] == 14 and a["depth"] == 0)})


def mbits(shift, value, k):
    """Millions of bits a second (k 0, 1) or bits (k 2, the buffer: scale + 4, as the design's stock figures say)."""
    return (value << (shift + (6 if k < 2 else 4))) / 1e6


def rate_fields(b, codec):
    o = b + RATE_OFF[codec]
    return [(u32(o + 8 * k), u32(o + 8 * k + 4)) for k in range(3)]


def sony_300_figures():
    figs = set()
    lv = set()
    for i in SONY_5760:
        r = L.ALL[i]
        assert r["codec"] == 14 and (r["w"], r["h"]) == (5760, 3240)
        b = profile_of(r)
        figs.add(tuple(rate_fields(b, 14)))
        lv.add(av[b + LEVEL_OFF[14]])
    assert len(figs) == 1 and lv == {LEVEL61[14]}, (figs, lv)
    (f,) = figs
    assert [round(mbits(s, v, k), 1) for k, (s, v) in enumerate(f)] == [300.0, 339.9, 340.0]
    return f


R300 = sony_300_figures()


def is_r300(b, codec):
    s, v = rate_fields(b, codec)[0]
    return round(mbits(s, v, 0), 1) >= R300_THRESHOLD


def pk(*a):
    return b"".join(struct.pack("<H", x) for x in a)


def rate_sites(sel, r300, anomalies=None):
    """The descriptor/profile sites (A1-desc, A2-profile, A2-rate, A2-level) for the descriptors sel, in the kit designs' order
    (per descriptor: A1 +0x38, A1 +0x78, A2 +0x04/+0x34/third raster/+0x4c, [A2-rate x3], A2-level). Every old value is read from
    av-cam.bin and checked against the shape the rule expects."""
    anomalies = [] if anomalies is None else anomalies
    out, info = [], []

    def add(off, old, new, kind, note):
        assert av[off:off + len(old)] == old, (hex(off), av[off:off + len(old)].hex(), old.hex())
        assert old != new
        out.append({"binary": "av-cam.bin", "kind": kind, "file_off": hex(off), "va": hex(VA_BASE + off), "old": old.hex(), "new": new.hex(),
                    "note": note, "code": False})

    for i in sel:
        r = L.ALL[i]
        c = r["codec"]
        base = L.T + i * L.STRIDE
        assert (r["w"], r["h"]) == RASTER_OLD and r["f4"] == 0
        dn = "descriptor #%d (%s, %s, %s, quality class %d, key %d)" % (i, CODEC[c], fmt(r), RATE_NAME[r["rate"]], r["qc"], r["key"])
        old = av[base + 0x38:base + 0x40]
        assert struct.unpack("<II", old) == (0, 1), (i, old.hex())
        add(base + 0x38, old, struct.pack("<II", 2, 6), "A1-desc", dn + ": +0x38, +0x3c: 0, 1 -> 2, 6 (as every two-core descriptor of this file)")
        old = av[base + 0x78:base + 0x82]
        assert u16(base + 0x78) == 0 and struct.unpack_from("<HH", old, 6) == RASTER_OLD, (i, old.hex())
        if old[2:6] != bytes.fromhex("01000000"):
            anomalies.append("descriptor #%d: bytes +0x7a..+0x7d are %s (the kit's 29 descriptors hold 01000000)" % (i, old[2:6].hex()))
        new = pk(2) + old[2:6] + pk(*RASTER_NEW)
        add(base + 0x78, old, new, "A1-desc", dn + ": UseCore +0x78: 0 -> 2; raster +0x7e: 3840x2160 -> 4224x2816 (the five bytes between are "
                                                  "written as they are)")
        b = profile_of(r)
        pn = "profile key %d" % r["key"]
        for o in (0x04, 0x34, RASTER3[c]):
            if o == 0x34:
                old = av[b + o:b + o + 8]
                assert struct.unpack("<II", old) == RASTER_OLD, (i, hex(o), old.hex())
                new = struct.pack("<II", *RASTER_NEW)
            else:
                old = av[b + o:b + o + 4]
                assert struct.unpack("<HH", old) == RASTER_OLD, (i, hex(o), old.hex())
                new = pk(*RASTER_NEW)
            add(b + o, old, new, "A2-profile", "%s: raster +0x%02x -> 4224x2816" % (pn, o))
        old = av[b + 0x4c:b + 0x58]
        assert struct.unpack_from("<I", old, 0)[0] == 5760 and struct.unpack_from("<H", old, 0xa)[0] == 0, (i, old.hex())
        want_between = {14: "0e00020101010000", 4: "0e00010101010000"}[c]
        if old[4:].hex() != want_between:
            anomalies.append("profile key %d: bytes +0x50..+0x57 are %s (the kit's %s profiles hold %s)" % (r["key"], old[4:].hex(), CODEC[c], want_between))
        new = struct.pack("<I", 6336) + old[4:10] + pk(1408)
        add(b + 0x4c, old, new, "A2-profile", "%s: +0x4c: 5760 -> 6336 (1.5 x the width, as in Sony's profiles); rows for the first core +0x56: "
                                              "0 -> 1408 (half the picture; the eight bytes between are written as they are)" % pn)
        hi = r300 and is_r300(b, c)
        stock = rate_fields(b, c)
        if hi:
            for k in range(3):
                o = b + RATE_OFF[c] + 8 * k
                (s0, v0), (s1, v1) = stock[k], R300[k]
                add(o, struct.pack("<II", s0, v0), struct.pack("<II", s1, v1), "A2-rate",
                    "%s: %s +0x%02x: %.1f -> %.1f million (shift and value %d, %d -> %d, %d; the figures of Sony's own 5760x3240 profiles)"
                    % (pn, RATE_FIELDS[k], RATE_OFF[c] + 8 * k, mbits(s0, v0, k), mbits(s1, v1, k), s0, v0, s1, v1))
        lo = b + LEVEL_OFF[c]
        assert av[lo] == LEVEL_OLD[c], (i, av[lo])
        nl = (LEVEL61 if hi else LEVEL6)[c]
        if hi:
            why = ("Level 6.1: the level of Sony's own 300 Mbps 5760x3240 profiles" if c == 14 else
                   "Level 6.1: Sony's 7680-wide AVC profiles carry it above the rates Level 6 allows")
        else:
            why = ("Level 6: the lowest level whose picture size limit holds 4224 by 2816; Sony's 7680-wide profiles of the same bit-rate "
                   "range carry it")
        add(lo, bytes([av[lo]]), bytes([nl]), "A2-level", "%s: level %d -> %d (%s)" % (pn, av[lo], nl, why))
        info.append({"descriptor": i, "family": "hs" if c == 14 else "s", "format": fmt(r), "rate": RATE_NAME[r["rate"]], "coding_rate_code": r["rate"],
                     "input_rate": 0, "quality_class": r["qc"], "f0c": r["fc"], "profile_key": r["key"], "pred_mode": av[base + 0x85],
                     "level_byte": av[lo], "profile_file_off": hex(b), "r300": hi,
                     "stock_millions": [round(mbits(s, v, k), 1) for k, (s, v) in enumerate(stock)]})
    return out, info


def key(p):
    return (p["binary"], int(p["file_off"], 16), p["old"], p["new"], p["kind"])


def byte_span(patches, binary="av-cam.bin"):
    s = set()
    for p in patches:
        if p["binary"] == binary:
            o = int(p["file_off"], 16)
            s |= set(range(o, o + len(p["old"]) // 2))
    return s


def in_record(off):
    """('desc', index, rate) / ('profile', base, rate) when off lies in a descriptor record or a 0x100 profile record, else None."""
    if L.T <= off < L.T + L.N * L.STRIDE:
        i = (off - L.T) // L.STRIDE
        return ("desc", i, L.ALL[i]["rate"])
    if PROF_LO <= off < PROF_HI:
        b = (off - 0xf8) // 0x100 * 0x100 + 0xf8
        return ("profile", b, u32(b + 0xc))
    return None
