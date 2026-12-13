# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 mlafx
# Based on Arcane Lantern's work, https://github.com/ArcaneLantern (A7S III open gate test kit); see NOTICE.
# (2026-12-13, 29.97p contribution) The 29.97p addition to the kit's design ogfile4224r300_s3_v1 (R19). Nothing is sent to a camera.
#
#   macos/.venv/bin/python -I -B windows/tools/modding/s3/gen_ogfile4224r300_30.py [--out-dir DIR]
#
# Builds the 29.97p addition for the R variant of the 4224x2816 state (the 100M settings at 300 Mbps, Level 6.1): the 29.97p descriptors and
# profiles by exactly the rules that reproduce R19's 236 rate-specific sites at 23.98p/25p (rules4224.py, checked again here before
# anything is written), applied ON TOP of R19, which holds the rate-independent sites (L1-comb, A0-unit, A3-clip, L4-mp4size).
# Every old value is asserted against av-cam.bin 5.01; no site overlaps an R19 site. Writes modding/designs/ogfile4224r300_30p_s3_draft.json.
# If modding/designs/ogfile4224_30p_s3_draft.json (gen_ogfile4224_30.py) exists, its descriptor selection is read (only) and must equal
# this one. The header W19 / W20 are built from is written by gen_mp4224r30.py from the design.
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fw_s3_501 as FW  # noqa: E402
import rules4224 as R  # noqa: E402

NAME = "ogfile4224r300_30p_s3_draft"
K30_DRAFT = FW.DESIGNS / "ogfile4224_30p_s3_draft.json"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=FW.DESIGNS)
    args = ap.parse_args()
    r19 = R.load("ogfile4224r300_s3_v1")
    # proof of the rules on the kit's own design first
    sel35 = R.select((3, 5))
    assert sel35 == sorted(x["descriptor"] for x in r19["descriptors"])
    got, _ = R.rate_sites(sel35, True)
    want = [p for p in r19["patches"] if p["binary"] == "av-cam.bin" and R.in_record(int(p["file_off"], 16))]
    assert sorted(map(R.key, got)) == sorted(map(R.key, want)) and len(want) == 236, "the rules do not reproduce R19"
    assert {p["note"] for p in got} == {p["note"] for p in want}

    sel = R.select((2,))
    source = "enc_lookup.py (ogfile4224_30p_s3_draft.json not present when this ran)"
    if K30_DRAFT.is_file():
        k = json.loads(K30_DRAFT.read_text(encoding="utf8"))
        ks = sorted(x["descriptor"] for x in k["descriptors"])
        assert ks == sel, ("ogfile4224_30p_s3_draft.json's selection differs", ks, sel)
        source = "enc_lookup.py; equal to ogfile4224_30p_s3_draft.json's selection"
    anomalies = []
    patches, info = R.rate_sites(sel, True, anomalies)
    r19_bytes = R.byte_span(r19["patches"])
    assert not (R.byte_span(patches) & r19_bytes), "overlaps an R19 site"
    assert all(R.in_record(int(p["file_off"], 16))[2] == 2 for p in patches)
    for p in patches:                                   # every old value once more, straight from the file
        o = int(p["file_off"], 16)
        assert R.av[o:o + len(p["old"]) // 2] == bytes.fromhex(p["old"])
    keys = Counter(x["profile_key"] for x in info)
    assert max(keys.values()) == 1, keys
    kinds = Counter(p["kind"] for p in patches)
    nbytes = sum(len(p["old"]) // 2 for p in patches)
    r300 = [x for x in info if x["r300"]]
    out = {
        "design": NAME,
        "title": "The 29.97p rows for ogfile4224r300_s3_v1: a 4224 by 2816 file on XAVC HS 4K and XAVC S 4K at 29.97p on both encoder "
                 "cores, the 100M settings (and any higher one) at 300 Mbps, Level 6.1 (DRAFT)",
        "status": "built from the firmware files (W19 / W20) and emulated offline (level 19/20); NOT RUN ON A CAMERA (neither XAVC S 4K "
                  "nor XAVC HS 4K at 29.97p, at any bit rate)",
        "credit": "Copyright (C) 2026 mlafx. Based on Arcane Lantern's work, https://github.com/ArcaneLantern (A7S III open gate test kit); "
                  "see NOTICE. (2026-12-13, 29.97p contribution)",
        "generated_by": "windows/tools/modding/s3/gen_ogfile4224r300_30.py (rules: rules4224.py, enc_lookup.py); header: gen_mp4224r30.py",
        "steps": {"apply": "W19", "put_back": "W20", "header": "expected_mp_%s.h" % NAME, "forms": "apply4224_30 / putback4224_30 --rate300"},
        "family": "hs_s",
        "build": "a7s3_501",
        "format": "XAVC HS 4K (HEVC) and XAVC S 4K (AVC)",
        "raster": [4224, 2816],
        "rates": ["29.97p"],
        "goes_with": "ogfile4224r300_s3_v1 (R19, applied first: it holds the rate-independent sites L1-comb, A0-unit, A3-clip and "
                     "L4-mp4size, which this draft does not repeat); the 4224x2816 state's other steps as for R19; sensor side for 29.97p "
                     "as the 4224x2816 state needs it (not part of this draft)",
        "artifact": "av-cam.bin",
        "artifact_sha256": {"av-cam.bin": R.AV_SHA},
        "summary": {"av-cam.bin": {"sites": len(patches), "bytes": nbytes, "code_sites": 0}},
        "sites_by_kind": dict(kinds),
        "level": "Level 6 (HEVC 180, AVC 60); Level 6.1 (183, 61) in the 300 Mbps profiles",
        "encoder_cores": "both (UseCore 2), as R19",
        "selection": "first answers to every 3840x2160 29.97p request (coding rate code 2), AVC and HEVC 10-bit; source: " + source,
        "rules": "exactly R19's, written in rules4224.py; at 23.98p/25p they reproduce all 236 of R19's rate-specific sites (offset, old, "
                 "new, kind and note)",
        "while_applied": [
            "with R19 also applied: 23.98p, 25p and 29.97p find their descriptors at 4224x2816; the formats' other frame rates find no "
            "descriptor and their recordings are refused at encoder open",
            "the 100M record settings at 29.97p (and any higher one of these formats) record at 300 Mbps; the lower settings keep their bit "
            "rate (as R19 at 23.98p/25p)",
            "without R19 this draft is incomplete: the encoder request raster, the unit-type row, the clip-format row and the MP4 header "
            "size are R19's",
            "the encoder side stays until a cold boot or the put back",
        ],
        "checks": [
            "av-cam.bin SHA-256 equals R19's artifact_sha256; libmpr.so is not touched",
            "the rules reproduce R19's 236 rate-specific sites at 23.98p/25p, notes included",
            "every old value is read from av-cam.bin 5.01 and has the shape the rule expects (asserted)",
            "no site overlaps an R19 site; every site lies in a descriptor or profile record with rate code 2",
            "each descriptor has exactly one profile record with its key and codec/rate/qc/chroma/depth",
        ],
        "not_checked": [
            "nothing was run on a camera: the 29.97p encoder open at 4224x2816 on two cores (356 million pixels a second) is untested",
            "the 300 Mbps figures at 29.97p are Sony's 5760x3240 HEVC figures, as R19 uses them at 23.98p/25p",
        ],
        "anomalies": anomalies,
        "descriptors": [{k: v for k, v in x.items() if k not in ("r300", "stock_millions", "profile_file_off")} for x in info],
        "profiles": [{"profile_key": x["profile_key"], "file_off": x["profile_file_off"], "stock_millions": x["stock_millions"], "r300": x["r300"]}
                     for x in info],
        "bit_rate_300": {"what": "three fields of each profile at 97 million or above: bit rate, highest bit rate, stream buffer (as R19)",
                         "profiles": [{"profile_key": x["profile_key"], "family": x["family"], "format": x["format"], "rate": x["rate"],
                                       "quality_class": x["quality_class"], "stock_millions": x["stock_millions"],
                                       "design_millions": [300.0, 339.9, 340.0]} for x in r300]},
        "patches": patches,
    }
    path = args.out_dir / f"{NAME}.json"
    FW.write_utf8_lf(path, json.dumps(out, indent=1) + "\n")
    print("wrote", path, "| sites", dict(kinds), "| bytes", nbytes)
    for x in info:
        print("  #%3d %-2s %s qc %2d key %6d level %3d stock %s%s" % (x["descriptor"], x["family"], x["format"], x["quality_class"],
                                                                       x["profile_key"], x["level_byte"], x["stock_millions"], "  -> 300 Mbps, 6.1" if x["r300"] else ""))
    print("anomalies:", anomalies or "none")


if __name__ == "__main__":
    main()
