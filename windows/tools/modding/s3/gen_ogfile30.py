# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 mlafx
# Based on Arcane Lantern's work, https://github.com/ArcaneLantern (A7S III open gate test kit); see NOTICE.
# (2026-12-13, 29.97p contribution) Builds the encoder-side design for a 3840 x 2560 file at 29.97p (XAVC S 4K / XAVC HS 4K 10-bit) from
# av-cam.bin 5.01, in the format of the kit's ogfile2560_hs_s_s3_v2.json, to be applied ON TOP of v2 (which already holds the
# rate-independent sites). Every old value is asserted. Reads firmware files only.
"""Write the encoder-side design ogfile2560_30p_s3_draft (steps Q19 / Q20) into modding/designs/.

  macos/.venv/bin/python -I -B windows/tools/modding/s3/gen_ogfile30.py [--out-dir DIR]

The header Q19 / Q20 are built from is written by gen_mp30.py from this file.
"""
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
import enc_lookup as L  # noqa: E402

NAME = "ogfile2560_30p_s3_draft"
V2P = FW.DESIGNS / "ogfile2560_hs_s_s3_v2.json"
VA_BASE = 0xffffffc001000000          # av-cam.bin file offset -> VA, as in v2 (0x39be48 -> 0xffffffc00139be48)
PROF_LO, PROF_HI = 0x3a0000, 0x3d1000
H_OLD, H_NEW = 2160, 2560
RATE30 = 2
EXPECTED = [60, 74, 26, 4, 7, 57, 42, 77, 427, 401, 562, 519, 479, 510]
CODEC_NAME = {4: "AVC", 14: "HEVC"}
LEVEL_OFF = {14: 0x9e, 4: 0xa7}       # profile byte holding the level (HEVC 150 = 5.0, AVC 51 = 5.1); checked against v2 below

av = L.d
v2 = json.loads(V2P.read_text(encoding="utf8"))
assert hashlib.sha256(av).hexdigest() == v2["artifact_sha256"]["av-cam.bin"], "av-cam.bin is not the v2 build"
assert hashlib.sha256(FW.fw_bytes("libmpr.so")).hexdigest() == v2["artifact_sha256"]["libmpr.so"], "libmpr.so is not the v2 build"
u16 = lambda o: struct.unpack_from("<H", av, o)[0]
u32 = lambda o: struct.unpack_from("<I", av, o)[0]


def fmt(r):
    return "4:2:%d %d-bit" % (2 if r["chroma"] else 0, 10 if r["depth"] else 8)


def profiles_by_key():
    """Every 0x100-byte profile record (start address ending in 0xf8) in the profile area, by key (+0x20)."""
    out = {}
    for b in range(PROF_LO + 0xf8, PROF_HI, 0x100):
        out.setdefault(u32(b + 0x20), []).append(b)
    return out


PROF_ALL = profiles_by_key()


def profile_of(r):
    """The profile record for descriptor r: key at +0x20 and the same codec (+0x0), frame-rate code (+0xc), descriptor +0xc (+0x10),
    quality class (+0x14), chroma (+0x18) and bit depth (+0x1c) as the descriptor (layout checked on v2's 29 profiles). A bare key search is not enough: keys 2, 4 and 6 also occur at +0x20 of
    other 0x100-aligned data in the area (0x3a41f8, 0x3a2bf8, 0x3a37f8, ...), which are not 3840x2160 profiles."""
    hits = [b for b in PROF_ALL.get(r["key"], [])
            if (u32(b), u32(b + 0xc), u32(b + 0x10), u32(b + 0x14), u32(b + 0x18), u32(b + 0x1c))
            == (r["codec"], r["rate"], r["fc"], r["qc"], r["chroma"], r["depth"])]
    return hits, PROF_ALL.get(r["key"], [])


def profile_sites(codec):
    # v2's rule, read from its 70 A2-profile sites: +0x06 (u16) and +0x38 (u32) for every profile, +0x8c (u16) for HEVC only
    return [(0x06, 2), (0x38, 4)] + ([(0x8c, 2)] if codec == 14 else [])


def check_v2_rules():
    """Re-derive v2's A2 sites and level bytes from its descriptors with the same rules; they must equal v2's."""
    want = sorted(int(p["file_off"], 16) for p in v2["patches"] if p["kind"] == "A2-profile")
    got = []
    for x in v2["descriptors"]:
        r = L.ALL[x["descriptor"]]
        hits, _ = profile_of(r)
        (b,) = hits
        got += [b + o for o, _ in profile_sites(r["codec"])]
        assert av[b + LEVEL_OFF[r["codec"]]] == x["level_byte"], x
        assert av[r["height_off"] - 0x80 + 0x85] == x["pred_mode"], x
    assert sorted(got) == want, "the profile rule does not reproduce v2"
    zero = [o for o in range(0x90) if all(av[L.T + x["descriptor"] * L.STRIDE + o] == 0 for x in v2["descriptors"])]
    return zero


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=FW.DESIGNS)
    args = ap.parse_args()
    zero_in_v2 = check_v2_rules()

    # the 29.97p answer set: first answers to every 3840x2160 29.97p request, AVC and HEVC 10-bit (XAVC HS 4K is 10-bit only)
    ans = L.answering(3840, 2160, (RATE30,))
    allc = sorted({a["i"] for a in ans.values() if a and a["codec"] in (4, 14)})
    dropped = [i for i in allc if L.ALL[i]["codec"] == 14 and L.ALL[i]["depth"] == 0]
    sel = [i for i in allc if i not in dropped]
    assert sorted(sel) == sorted(EXPECTED), sel
    # same filter reproduces v2's 29 at 23.98p/25p
    v2set = sorted({a["i"] for a in L.answering(3840, 2160, (3, 5)).values()
                    if a and a["codec"] in (4, 14) and not (a["codec"] == 14 and a["depth"] == 0)})
    assert v2set == sorted(x["descriptor"] for x in v2["descriptors"])

    hevc = sorted(i for i in sel if L.ALL[i]["codec"] == 14)
    avc = sorted(i for i in sel if L.ALL[i]["codec"] == 4)
    v2_offs = {(p["binary"], int(p["file_off"], 16)): p for p in v2["patches"]}
    v2_bytes = set()
    for p in v2["patches"]:
        if p["binary"] == "av-cam.bin":
            o = int(p["file_off"], 16)
            v2_bytes |= set(range(o, o + len(p["old"]) // 2))

    patches, descs, anomalies, prof_info = [], [], [], []
    key_users = Counter(L.ALL[i]["key"] for i in sel)
    for i, k in key_users.items():
        if k > 1:
            anomalies.append("profile key %d is used by %d of the 14 descriptors" % (i, k))
    v2_keys = {x["profile_key"] for x in v2["descriptors"]}

    def add(off, old, new, kind, note):
        assert av[off:off + len(old)] == old, (hex(off), av[off:off + len(old)].hex(), old.hex())
        span = set(range(off, off + len(old)))
        assert not (span & v2_bytes), "overlaps a v2 site at %#x" % off
        patches.append({"binary": "av-cam.bin", "kind": kind, "file_off": hex(off), "va": hex(VA_BASE + off),
                        "old": old.hex(), "new": new.hex(), "note": note, "code": False})

    for i in hevc + avc:
        r = L.ALL[i]
        assert r["rate"] == RATE30 and r["w"] == 3840 and r["h"] == H_OLD and r["f4"] == 0, r
        base = L.T + i * L.STRIDE
        assert u16(base + 0x7e) == 3840 and u16(base + 0x80) == H_OLD
        nz = {hex(o): av[base + o] for o in zero_in_v2 if av[base + o] != 0}
        if nz:
            anomalies.append("descriptor #%d: non-zero at descriptor bytes that are 0 in all 29 v2 descriptors: %s" % (i, nz))
        add(base + 0x80, struct.pack("<H", H_OLD), struct.pack("<H", H_NEW), "A1-desc",
            "descriptor #%d (%s, 29.97p, input rate 0, quality class %d, key %d): height -> 2560" % (i, fmt(r), r["qc"], r["key"]))
        bl, allk = profile_of(r)
        if len(allk) != 1:
            anomalies.append("profile key %d (descriptor #%d): %d records carry the key at +0x20 (%s); %d match the descriptor's "
                             "codec/rate/qc/chroma/depth" % (r["key"], i, len(allk), ", ".join(hex(x) for x in allk), len(bl)))
        if len(bl) != 1:
            anomalies.append("profile key %d (descriptor #%d): %d records in the profile area" % (r["key"], i, len(bl)))
            raise SystemExit("profile records for key %d: %s" % (r["key"], [hex(b) for b in bl]))
        b = bl[0]
        if r["key"] in v2_keys:
            anomalies.append("profile key %d (descriptor #%d) is also a v2 profile" % (r["key"], i))
        pc, prate, pw, ph = u32(b), u32(b + 0xc), u16(b + 4), u16(b + 6)
        if prate != RATE30:
            anomalies.append("profile key %d: frame-rate code %d, not 2" % (r["key"], prate))
        if pc != r["codec"]:
            anomalies.append("profile key %d: codec %d, descriptor codec %d" % (r["key"], pc, r["codec"]))
        assert (pw, ph) == (3840, H_OLD), (r["key"], pw, ph)
        lvl = av[b + LEVEL_OFF[r["codec"]]]
        prof_info.append({"key": r["key"], "file_off": hex(b), "codec": pc, "rate_code": prate, "level_byte": lvl})
        descs.append({"descriptor": i, "codec": CODEC_NAME[r["codec"]], "format": fmt(r), "rate": "29.97p",
                      "coding_rate_code": r["rate"], "input_rate": 0, "quality_class": r["qc"], "f0c": r["fc"],
                      "profile_key": r["key"], "pred_mode": av[base + 0x85], "use_core": 0, "level_byte": lvl})

    for i in hevc + avc:
        r = L.ALL[i]
        (b,) = profile_of(r)[0]
        for o, n in profile_sites(r["codec"]):
            add(b + o, H_OLD.to_bytes(n, "little"), H_NEW.to_bytes(n, "little"), "A2-profile",
                "profile key %d: raster height +0x%02x -> 2560" % (r["key"], o))

    # stock heights the rule leaves alone (for the report, not changed): AVC profiles' second raster copy
    avc_other = [hex(profile_of(L.ALL[i])[0][0] + 0x90) for i in avc if u16(profile_of(L.ALL[i])[0][0] + 0x90) == H_OLD]

    kinds = Counter(p["kind"] for p in patches)
    nbytes = sum(len(p["old"]) // 2 for p in patches)
    out = {
        "design": NAME,
        "title": "A 3840 by 2560 file on XAVC HS 4K and on XAVC S 4K at 29.97p: the 29.97p rows for ogfile2560_hs_s_s3_v2 (DRAFT label "
                 "kept: the libraries carry it)",
        "status": "RAN ON A CAMERA (apply only): Q19 (form apply30: on top of L19, with P5) on one A7S III 5.01, NTSC (59.94 Hz "
                  "system), on 2026-12-13: XAVC S 4K 4:2:2 10-bit clips of 3840 x 2560 at 29.97p; the camera was put back by a battery "
                  "pull. Built from the firmware files and emulated offline (level 19/20). NOT run on a camera: Q20 (put back), XAVC HS 4K "
                  "(HEVC) at 29.97p and the XAVC S 4K formats other than 4:2:2 10-bit",
        "credit": "Copyright (C) 2026 mlafx. Based on Arcane Lantern's work, https://github.com/ArcaneLantern (A7S III open gate test kit); "
                  "see NOTICE. (2026-12-13, 29.97p contribution)",
        "generated_by": "windows/tools/modding/s3/gen_ogfile30.py (descriptor lookup: enc_lookup.py); header: gen_mp30.py",
        "steps": {"apply": "Q19", "put_back": "Q20", "header": "expected_mp_%s.h" % NAME, "forms": "apply30 / putback30"},
        "family": "hs_s",
        "format": "XAVC HS 4K (HEVC, 10-bit) and XAVC S 4K (AVC)",
        "raster": [3840, 2560],
        "rates": ["29.97p"],
        "build": "a7s3_501",
        "goes_with": "ogfile2560_hs_s_s3_v2 (applied first: it holds the rate-independent sites L1-comb, A0-unit, A3-clip and "
                     "L4-mp4size, which this draft does not repeat), on top of dmmwb4688_v1 + ogsq_v3 (the baseline) and "
                     "outsz2560_v1 (the output size); sensor side for 29.97p: ogsq30_s3_draft (drive mode 0x820)",
        "artifact": "av-cam.bin",
        "artifact_sha256": {"av-cam.bin": v2["artifact_sha256"]["av-cam.bin"]},
        "summary": {"av-cam.bin": {"sites": len(patches), "bytes": nbytes, "code_sites": 0}},
        "sites_by_kind": dict(kinds),
        "level": "the stock level bytes are kept (HEVC %s, AVC %s as the profiles have them)" % (
            "/".join(str(x) for x in sorted({p["level_byte"] for p in prof_info if p["codec"] == 14})),
            "/".join(str(x) for x in sorted({p["level_byte"] for p in prof_info if p["codec"] == 4}))),
        "while_applied": [
            "with v2 also applied: 23.98p, 25p and 29.97p find their descriptors at 2,560 rows; the format's other frame rates "
            "find no descriptor and their recordings are refused at encoder open",
            "without v2 this draft is incomplete: the libmpr.so request height, the unit-type row, the clip-format row and the "
            "MP4 track height are v2's",
            "other formats are not touched",
            "the encoder side stays until a cold boot or the put back",
        ],
        "checks": [
            "av-cam.bin and libmpr.so SHA-256 equal v2's artifact_sha256",
            "enc_lookup.py's first-match model with HEVC 8-bit excluded reproduces v2's 29 descriptors at 23.98p/25p",
            "the same model gives these 14 descriptors at 29.97p (HEVC 8-bit #400, #507, #516 excluded)",
            "v2's 70 A2 sites are reproduced by the rule +0x06/+0x38 for every profile, +0x8c for HEVC profiles",
            "every old value here is 2160 (7008 / 70080000); no site overlaps a v2 site",
            "each descriptor has exactly one profile record with its key at +0x20 and its codec/rate/qc/chroma/depth; that "
            "record's width/height at +0x4/+0x6 are 3840/2160 (the same selection reproduces v2's 29 profile records)",
        ],
        "not_checked": [
            "on a camera only XAVC S 4K 4:2:2 10-bit at 29.97p was recorded; the other descriptors' encoder open is untested",
            "the AVC profiles' raster copy at +0x90 (2160) is left stock, as v2 leaves it for 23.98p/25p",
            "input_rate and use_core are copied as 0 from v2's convention; their offsets in the descriptor are not identified "
            "(every byte that is 0 in all 29 v2 descriptors is 0 here too, unless listed under anomalies)",
        ],
        "anomalies": anomalies,
        "profiles": prof_info,
        "descriptors": descs,
        "patches": patches,
    }
    path = args.out_dir / f"{NAME}.json"
    FW.write_utf8_lf(path, json.dumps(out, indent=1) + "\n")
    print("wrote", path, "| sites", dict(kinds), "| bytes", nbytes)
    print("dropped HEVC 8-bit:", dropped)
    for x in descs:
        print("  #%3d %-4s qc %2d %s key %6d level %d" % (x["descriptor"], x["codec"], x["quality_class"], x["format"],
                                                         x["profile_key"], x["level_byte"]))
    print("profiles:", [(p["key"], p["file_off"], p["rate_code"]) for p in prof_info])
    print("AVC +0x90 heights left stock:", avc_other)
    print("anomalies:", anomalies or "none")


if __name__ == "__main__":
    main()
