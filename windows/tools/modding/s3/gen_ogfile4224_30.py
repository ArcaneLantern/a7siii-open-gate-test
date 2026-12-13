# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 mlafx
# Based on Arcane Lantern's work, https://github.com/ArcaneLantern (A7S III open gate test kit); see NOTICE.
# (2026-12-13, 29.97p contribution) Builds the 29.97p addition to the kit's design ogfile4224_s3_v1 (K19). Reads firmware files and design
# JSON only.
#
#   macos/.venv/bin/python -I -B windows/tools/modding/s3/gen_ogfile4224_30.py [--out-dir DIR]
#
# 1. Classifies every site of ogfile4224_s3_v1 by kind and REPRODUCES its whole site list (binary, kind, offset, old, new, va, note, code) and
#    its descriptor list from rules: the table kinds (A1-desc, A2-profile, A2-level) from enc_lookup.py's first-answer model at 3840x2160,
#    23.98p/25p, plus a per-descriptor / per-profile byte rule; the rate-independent kinds (L1-comb, A0-unit, A3-clip, L4-mp4size) are taken
#    over verbatim and their rate independence is checked against the code / tables that use them.
# 2. Writes modding/designs/ogfile4224_30p_s3_draft.json: the same rule applied to the 29.97p first answers (rate code 2), to be applied ON TOP of K19.
#    Every old value is asserted against av-cam.bin 5.01; no site overlaps a K19 site or a K19 guard.
# Nothing here talks to a camera. The header F19 / F20 are built from is written by gen_mp4224_30.py from the design.
import argparse
import hashlib
import json
import struct
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fw_s3_501 as FW  # noqa: E402
import enc_lookup as L  # noqa: E402  (the verified re-implementation of av-cam.bin 0x21fc6c)

NAME = "ogfile4224_30p_s3_draft"
K19P = FW.DESIGNS / "ogfile4224_s3_v1.json"
VA_BASE = 0xffffffc001000000
PROF_LO, PROF_HI = 0x3a0000, 0x3d1000
W_OLD, H_OLD, W_NEW, H_NEW = 3840, 2160, 4224, 2816
RATE30 = 2
RATE_LABEL = {2: "29.97p", 3: "25p", 5: "23.98p"}
FAMILY = {14: ("hs", "XAVC HS 4K (HEVC)"), 4: ("s", "XAVC S 4K (AVC)")}
LEVEL = {14: (0x9e, 150, 180), 4: (0xa7, 51, 60)}       # profile byte, stock level (5.0 / 5.1), K19's Level 6
RASTER2 = {14: 0x8a, 4: 0x8e}                         # second raster copy in the profile (w, h u16)
TABLE_KINDS = ("A1-desc", "A2-profile", "A2-level")
INDEP_KINDS = ("L1-comb", "A0-unit", "A3-clip", "L4-mp4size")

av = L.d
k19 = json.loads(K19P.read_text(encoding="utf8"))
SHA = {"libmpr.so": hashlib.sha256(FW.fw_bytes("libmpr.so")).hexdigest(), "av-cam.bin": hashlib.sha256(av).hexdigest()}
assert k19["artifact_sha256"] == SHA, "firmware files are not K19's build"
u16 = lambda o: struct.unpack_from("<H", av, o)[0]
u32 = lambda o: struct.unpack_from("<I", av, o)[0]


def fmt(r):
    return "4:2:%d %d-bit" % (2 if r["chroma"] else 0, 10 if r["depth"] else 8)


PROF_ALL = {}
for _b in range(PROF_LO + 0xf8, PROF_HI, 0x100):
    PROF_ALL.setdefault(u32(_b + 0x20), []).append(_b)


def profile_of(r):
    """The one profile record of descriptor r (key at +0x20 and codec/rate/fc/qc/chroma/depth at +0x0/+0xc/+0x10/+0x14/+0x18/+0x1c),
    as gen_ogfile30.py selects it."""
    hits = [b for b in PROF_ALL.get(r["key"], [])
            if (u32(b), u32(b + 0xc), u32(b + 0x10), u32(b + 0x14), u32(b + 0x18), u32(b + 0x1c))
            == (r["codec"], r["rate"], r["fc"], r["qc"], r["chroma"], r["depth"])]
    assert len(hits) == 1, (r["i"], [hex(b) for b in hits])
    return hits[0]


def answer_set(rates):
    """First answers to every 3840x2160 request at these rates, AVC and HEVC, HEVC 8-bit left out (XAVC HS 4K is 10-bit only)."""
    return sorted({a["i"] for a in L.answering(W_OLD, H_OLD, rates).values()
                   if a and a["codec"] in (4, 14) and not (a["codec"] == 14 and a["depth"] == 0)})


def order(idx):
    """K19's order: HEVC (hs) descriptors first, then AVC (s), each ascending."""
    return sorted(i for i in idx if L.ALL[i]["codec"] == 14) + sorted(i for i in idx if L.ALL[i]["codec"] == 4)


def table_sites(i):
    """The rule, read from K19's 29 descriptors: 2 descriptor sites, 4 profile sites and the level byte. Returns (patches, descriptor entry)."""
    r = L.ALL[i]
    c = r["codec"]
    assert r["w"] == W_OLD and r["h"] == H_OLD and r["f4"] == 0, r
    rate = RATE_LABEL[r["rate"]]
    base = L.T + i * L.STRIDE
    fam, fname = FAMILY[c]
    dname = "descriptor #%d (%s, %s, %s, quality class %d, key %d)" % (i, fname, fmt(r), rate, r["qc"], r["key"])
    out = []

    def add(kind, off, old, new, note):
        assert av[off:off + len(old)] == old, (hex(off), av[off:off + len(old)].hex(), old.hex())
        assert len(old) == len(new) <= 16 and old != new
        out.append({"binary": "av-cam.bin", "kind": kind, "file_off": hex(off), "va": hex(VA_BASE + off), "old": old.hex(),
                    "new": new.hex(), "note": note, "code": False})

    # A1-desc: +0x38/+0x3c (0, 1) -> (2, 6), the pair every two-core AVC/HEVC descriptor of the table carries
    add("A1-desc", base + 0x38, struct.pack("<II", 0, 1), struct.pack("<II", 2, 6),
        "%s: +0x38, +0x3c: 0, 1 -> 2, 6 (as every two-core descriptor of this file)" % dname)
    # A1-desc: UseCore +0x78 0 -> 2, five bytes kept, raster +0x7e
    old = av[base + 0x78:base + 0x82]
    assert old[0] == 0 and old[6:] == struct.pack("<HH", W_OLD, H_OLD), old.hex()
    add("A1-desc", base + 0x78, old, bytes([2]) + old[1:6] + struct.pack("<HH", W_NEW, H_NEW),
        "%s: UseCore +0x78: 0 -> 2; raster +0x7e: 3840x2160 -> 4224x2816 (the five bytes between are written as they are)" % dname)
    b = profile_of(r)
    k = r["key"]
    for o, fmt_ in ((0x04, "<HH"), (0x34, "<II"), (RASTER2[c], "<HH")):
        add("A2-profile", b + o, struct.pack(fmt_, W_OLD, H_OLD), struct.pack(fmt_, W_NEW, H_NEW),
            "profile key %d: raster +0x%02x -> 4224x2816" % (k, o))
    old = av[b + 0x4c:b + 0x58]
    assert struct.unpack_from("<I", old, 0)[0] == W_OLD * 3 // 2 and struct.unpack_from("<H", old, 0xa)[0] == 0, old.hex()
    add("A2-profile", b + 0x4c, old, struct.pack("<I", W_NEW * 3 // 2) + old[4:10] + struct.pack("<H", H_NEW // 2),
        "profile key %d: +0x4c: 5760 -> 6336 (1.5 x the width, as in Sony's profiles); rows for the first core +0x56: 0 -> 1408 "
        "(half the picture; the eight bytes between are written as they are)" % k)
    lo, lv_old, lv_new = LEVEL[c]
    add("A2-level", b + lo, bytes([lv_old]), bytes([lv_new]),
        "profile key %d: level %d -> %d (Level 6: the lowest level whose picture size limit holds 4224 by 2816; Sony's 7680-wide "
        "profiles of the same bit-rate range carry it)" % (k, lv_old, lv_new))
    desc = {"descriptor": i, "family": fam, "format": fmt(r), "rate": rate, "coding_rate_code": r["rate"], "input_rate": 0,
            "quality_class": r["qc"], "f0c": r["fc"], "profile_key": k, "pred_mode": av[base + 0x85], "level_byte": lv_old}
    return out, desc, b


def spans(patches, binary="av-cam.bin"):
    s = set()
    for p in patches:
        if p["binary"] == binary:
            o = int(p["file_off"], 16)
            s |= set(range(o, o + len(p["old"]) // 2))
    return s


def rate_independence_checks():
    """Code / table evidence that the K19 kinds outside the descriptor and profile tables carry no frame rate."""
    lm = FW.fw_bytes("libmpr.so")
    ev = {}
    # A0-unit: the unit-type row is chosen at 0x217c4c..0x218054 from pixels = w*h and pixel rate = pixels * fps(rate code) (fps table
    # 0x32b8f0, read through 0x275098): row 3 if pixels >= 8,847,361, as long as the pixel rate <= 995,328,000 and pixels <= 33,177,600.
    fps = [u32(0x32b8f0 + 4 * k) for k in range(15)]
    assert fps[2] == 30 and fps[3] == 25 and fps[5] == 24 and fps[0] == 60
    # mov w8,#0x210000; movk w8,#0xc001; add x8,x8,#0x654,lsl #12 (8,847,361); mov/movk w9 = 33,177,600; mov/movk w9 = 995,328,000;
    # orr w8,wzr,#2; cinc w26,w8,hs (row 2, or 3 when pixels >= 8,847,361)
    words = {0x217f54: 0x52a00428, 0x217f58: 0x72980028, 0x217f5c: 0x91595108, 0x217fe8: 0x52a03f49, 0x217fec: 0x72880009,
             0x217ff8: 0x52a76a69, 0x217ffc: 0x72900009, 0x21800c: 0x321f03e8, 0x218014: 0x1a88351a}
    for o, w in words.items():
        assert u32(o) == w, (hex(o), hex(u32(o)), hex(w))
    px = W_NEW * H_NEW
    rows = {}
    for rc in (5, 3, 2):
        pr = px * fps[rc]
        assert px >= 8847361 and px <= 33177600 and pr <= 995328000
        rows[RATE_LABEL[rc]] = {"fps_used": fps[rc], "pixel_rate": pr, "unit_row": 3}
    ev["A0-unit"] = {"rate_dependent": False, "why": "row chosen by pixel count (>= 8,847,361 -> row 3) at 0x217f54..0x218014; the pixel "
                     "rate only bounds it (<= 995,328,000 /s); 4224x2816 gives row 3 at all three rates", "per_rate": rows}
    # A3-clip: 0x195800 walks the clip-format table (0x38bbdc, 16-byte rows) matching progressive flag (+0xb9), width (+0xa0), height (+0xa2)
    assert u32(0x195818) == 0x3942e66a and u32(0x195830) == 0x7941426c and u32(0x19584c) == 0x7941466c
    ev["A3-clip"] = {"rate_dependent": False, "why": "0x195800 matches rows on progressive flag, width and height only"}
    # L1-comb: g_videoParamComb rows (libmpr 0x2d4408, 0x18 bytes) hold codec, w/h and three format flags; no frame-rate field
    comb = [struct.unpack_from("<IHH4I", lm, 0x2d4408 + 0x18 * n) for n in range(12)]
    assert all(c[1:3] == (3840, 2160) for n, c in enumerate(comb) if n in (0, 2, 5, 7))
    ev["L1-comb"] = {"rate_dependent": False, "why": "the four rows (0, 2, 5, 7) are codec/chroma/depth rows; a row has no rate field"}
    ev["L4-mp4size"] = {"rate_dependent": False, "why": "nine libmpr.so instructions: w/h constants per codec (combs 0,2 / 5,7), a 7680 "
                        "compare (stsd, PROF aspect) and the PROF width read; none reads or tests a frame rate"}
    return ev


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=FW.DESIGNS)
    args = ap.parse_args()
    # ------------------------------------------------------------------ 1. classify and reproduce K19
    kinds = Counter(p["kind"] for p in k19["patches"])
    assert set(kinds) == set(TABLE_KINDS) | set(INDEP_KINDS), kinds
    k19_set = order(answer_set((3, 5)))
    assert k19_set == [x["descriptor"] for x in k19["descriptors"]], "the model does not give K19's descriptors"
    rebuilt, rdesc, k19_prof = [], [], {}
    for i in k19_set:
        p, dsc, b = table_sites(i)
        rebuilt += p
        rdesc.append(dsc)
        k19_prof[i] = b
    head = [p for p in k19["patches"] if p["kind"] in ("L1-comb", "A0-unit")]
    tail = [p for p in k19["patches"] if p["kind"] in ("A3-clip", "L4-mp4size")]
    assert k19["patches"][:len(head)] == head and k19["patches"][-len(tail):] == tail
    full = head + rebuilt + tail
    assert full == k19["patches"], "the rule does not reproduce K19's patch list"
    assert rdesc == k19["descriptors"], "the rule does not reproduce K19's descriptor list"
    print("K19 reproduced: %d patches identical (kind, offset, old, new, va, note, code, order); %d descriptors identical"
          % (len(full), len(rdesc)))
    print("  by kind:", dict(kinds))

    # ------------------------------------------------------------------ 2. the 29.97p counterparts
    sel = order(answer_set((RATE30,)))
    assert len(sel) == 14, sel
    patches, descs, pairs = [], [], []
    k19_bytes, sib_check = spans(k19["patches"]), []
    for i in sel:
        r = L.ALL[i]
        p, dsc, b = table_sites(i)
        dsc["rate"] = "29.97p"
        # K19 siblings: same codec / fc / qc / chroma / depth at 23.98p or 25p
        sibs = [j for j in k19_set if all(L.ALL[j][f] == r[f] for f in ("codec", "fc", "qc", "chroma", "depth"))]
        assert sibs, i
        site_offs_d = set(range(0x38, 0x40)) | set(range(0x78, 0x82))
        site_offs_p = (set(range(0x04, 0x08)) | set(range(0x34, 0x3c)) | set(range(RASTER2[r["codec"]], RASTER2[r["codec"]] + 4))
                       | set(range(0x4c, 0x58)) | {LEVEL[r["codec"]][0]})
        for j in sibs:
            dj, pj = L.T + j * L.STRIDE, k19_prof[j]
            dd = [o for o in range(0x90) if av[L.T + i * L.STRIDE + o] != av[dj + o]]
            pd = [o for o in range(0x100) if av[b + o] != av[pj + o]]
            assert set(dd) <= {0x8, 0x28, 0x29}, (i, j, dd)                      # rate code and profile key only
            assert not (set(pd) & site_offs_p) and not (set(dd) & site_offs_d), (i, j, pd)
            # the K19 sibling's sites, moved to this record, give exactly these sites
            pj_sites, _, _ = table_sites(j)
            assert [(x["kind"], int(x["file_off"], 16) - (L.T + j * L.STRIDE if x["kind"] == "A1-desc" else pj), x["old"], x["new"]) for x in pj_sites] \
                == [(x["kind"], int(x["file_off"], 16) - (L.T + i * L.STRIDE if x["kind"] == "A1-desc" else b), x["old"], x["new"]) for x in p]
            sib_check.append({"descriptor": i, "k19_sibling": j, "sibling_rate": RATE_LABEL[L.ALL[j]["rate"]],
                              "descriptor_differs_at": [hex(o) for o in dd], "profile_differs_at": [hex(o) for o in pd]})
        pairs.append((i, sibs))
        patches += p
        descs.append(dsc)
    mine = spans(patches)
    assert not (mine & k19_bytes), "a draft site overlaps a K19 site"
    # K19's guards (gen_s3_write.py rule): unit row 2, clip row 5, K19 descriptors' key words
    UNIT, CLIP = 0x38d8c8, 0x38bbdc
    k19_guards = {(UNIT + 0x20, 16), (CLIP + 0x50, 16)} | {(L.T + x["descriptor"] * 0x90 + 0x28, 4) for x in k19["descriptors"]}
    gb = set().union(*(set(range(o, o + n)) for o, n in k19_guards))
    assert not (mine & gb), "a draft site lies on a K19 guard"
    # every old value equals the file (table_sites asserts it); also: the K19-applied image still holds them
    img = bytearray(av)
    for p in k19["patches"]:
        if p["binary"] == "av-cam.bin":
            o = int(p["file_off"], 16)
            img[o:o + len(p["old"]) // 2] = bytes.fromhex(p["new"])
    for p in patches:
        o = int(p["file_off"], 16)
        assert img[o:o + len(p["old"]) // 2] == bytes.fromhex(p["old"])
    ev = rate_independence_checks()

    kinds30 = Counter(p["kind"] for p in patches)
    nbytes = sum(len(p["old"]) // 2 for p in patches)
    out = {
        "design": NAME,
        "title": "A 4224 by 2816 file on XAVC HS 4K and XAVC S 4K at 29.97p: the 29.97p descriptors and profiles for ogfile4224_s3_v1 "
                 "(two encoder cores, Level 6), DRAFT label kept: the libraries carry it",
        "status": "RAN ON A CAMERA (apply only): F19 (form apply4224_30: on top of K19, with T5) on one A7S III 5.01, NTSC (59.94 Hz "
                  "system), on 2026-12-13: XAVC S 4K 4:2:2 10-bit clips of 4224 x 2816 at 29.97p (H.264 High 4:2:2 Level 6.0); the camera "
                  "was put back by a battery pull. Built from the firmware files and emulated offline (level 19/20). NOT run on a camera: "
                  "F20 (put back), XAVC HS 4K (HEVC) at 29.97p, the XAVC S 4K formats other than 4:2:2 10-bit, F19 on top of J19 (--no-meta)",
        "credit": "Copyright (C) 2026 mlafx. Based on Arcane Lantern's work, https://github.com/ArcaneLantern (A7S III open gate test kit); "
                  "see NOTICE. (2026-12-13, 29.97p contribution)",
        "generated_by": "windows/tools/modding/s3/gen_ogfile4224_30.py (descriptor lookup: enc_lookup.py); header: gen_mp4224_30.py",
        "steps": {"apply": "F19", "put_back": "F20", "header": "expected_mp_%s.h" % NAME, "forms": "apply4224_30 / putback4224_30"},
        "family": "hs_s",
        "build": "a7s3_501",
        "format": "XAVC HS 4K (HEVC, 10-bit) and XAVC S 4K (AVC)",
        "raster": [W_NEW, H_NEW],
        "rates": ["29.97p"],
        "goes_with": "ogfile4224_s3_v1 (K19, applied first: it holds the rate-independent sites L1-comb, A0-unit, A3-clip and L4-mp4size, "
                     "which this draft does not repeat); sensor side for 29.97p not included",
        "artifact": "av-cam.bin",
        "artifact_sha256": SHA,
        "summary": {"av-cam.bin": {"sites": len(patches), "bytes": nbytes, "code_sites": 0}, "libmpr.so": {"sites": 0, "bytes": 0, "code_sites": 0}},
        "sites_by_kind": dict(kinds30),
        "level": "Level 6 (HEVC 180, AVC 60), as K19; at 29.97p 4224x2816 is 46,464 macroblocks / 11,894,784 luma samples a picture, "
                 "1.39 M macroblocks / 356.5 M samples a second: Level 6.0 holds both (Level 5.x fails the picture size)",
        "encoder_cores": "both (UseCore 2, +0x38/+0x3c = 2, 6), as K19 and as Sony's own two-core 29.97p descriptors (e.g. #464 5760x3240, "
                         "#23 / #32 7680x4320)",
        "rate_dependence": {
            "A1-desc": {"rate_dependent": True, "why": "one descriptor per (format, quality class, rate); the 29.97p descriptor differs "
                        "from its K19 sibling only at +0x8 (rate code) and +0x28/+0x29 (profile key)"},
            "A2-profile": {"rate_dependent": True, "why": "one profile per descriptor; the 29.97p profile differs from its K19 sibling "
                           "only at +0xc (rate code), +0x20/+0x21 (key), the GOP fields (+0x98/+0x9a HEVC, +0x9c/+0x9e AVC) and the "
                           "frame period (+0xce HEVC at 240 kHz, +0xd2 AVC at 120 kHz); none of these is a K19 site offset"},
            "A2-level": {"rate_dependent": True, "why": "one byte per profile (the value itself, Level 6, is the same at 29.97p)"},
            **ev},
        "k19_siblings": sib_check,
        "while_applied": [
            "with K19 also applied: 23.98p, 25p and 29.97p find their descriptors at 4224 x 2816 (two cores, Level 6)",
            "without K19 this draft is incomplete: the libmpr.so request raster, the unit-type row 3, the clip-format row and the MP4 "
            "header size are K19's",
            "other formats are not touched",
        ],
        "checks": [
            "av-cam.bin and libmpr.so SHA-256 equal ogfile4224_s3_v1's artifact_sha256",
            "the same rule reproduces all %d K19 patches (order, offsets, old, new, notes) and its 29 descriptors" % len(full),
            "enc_lookup.py's first-match model (HEVC 8-bit excluded) gives these 14 descriptors at 29.97p",
            "each 29.97p descriptor/profile differs from its K19 siblings only at rate fields, none on a site offset; the sibling's K19 "
            "sites moved onto the 29.97p record are byte-identical to these",
            "every old value equals av-cam.bin 5.01 and still holds with K19 applied; no site overlaps a K19 site or a K19 guard",
        ],
        "not_checked": [
            "on a camera only XAVC S 4K 4:2:2 10-bit at 4224 x 2816 x 29.97p (356.5 M pixels a second on two cores) was recorded; "
            "the other descriptors' encoder open is untested",
            "ES / frame-buffer block sizes (unit row 3) are fixed ids; whether they hold a 29.97p stream at the same bit rate class is "
            "assumed from K19 (the bit rates per class are the menu's, not rate-scaled here)",
            "sensor side for 0x820 at 4224 x 2816 (ogh2816-type records for drive mode 0x820) is not part of this draft",
        ],
        "anomalies": [],
        "descriptors": descs,
        "patches": patches,
    }
    path = args.out_dir / f"{NAME}.json"
    FW.write_utf8_lf(path, json.dumps(out, indent=1) + "\n")
    print("wrote %s | sites %s | bytes %d" % (path, dict(kinds30), nbytes))
    for x, (i, s) in zip(descs, pairs):
        print("  #%3d %-2s %s qc %2d key %6d level %d -> %d  K19 siblings %s" % (i, x["family"], x["format"], x["quality_class"],
              x["profile_key"], x["level_byte"], LEVEL[L.ALL[i]["codec"]][2], s))
    print("rate-independent kinds:", {k: v["rate_dependent"] for k, v in ev.items()})


if __name__ == "__main__":
    main()
