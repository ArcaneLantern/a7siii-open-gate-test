# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 mlafx
# Based on Arcane Lantern's work, https://github.com/ArcaneLantern (A7S III open gate test kit); see NOTICE.
# (2026-12-13, 29.97p contribution, the 4224 x 2816 state) Derives drive mode 0x820's sensor side from the kit's design
# ogh2816_s3_v1. An adapted copy of make_30p.py: the source design is ogh2816_s3_v1 (its 19
# sensor cells, its two picture records, stored ratio 27/32) instead of ogsq_s3_v5; extra checks (ogh2816's cells vs v5's, reproduction of
# ogh2816's 0x8c0 record, 0x820 record vs ogsq30_s3_draft's).
"""Write the sensor-side design oghx30_s3_draft (steps T5 / T6) into modding/designs/.

  macos/.venv/bin/python -I -B windows/tools/modding/s3/make_oghx30.py [--out-dir DIR]

Reads ogsq30_s3_draft.json (make_30p.py) from modding/designs/. The header T5 / T6 are built from is written by gen_oghx30_write.py.
"""
import argparse
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fw_s3_501 as FW  # noqa: E402
import emu_records as E  # noqa: E402

NAME = "oghx30_s3_draft"
DES = FW.DESIGNS
OGH = json.loads((DES / "ogh2816_s3_v1.json").read_text(encoding="utf8"))
V5 = json.loads((DES / "ogsq_s3_v5.json").read_text(encoding="utf8"))
OGSQ30 = json.loads((DES / "ogsq30_s3_draft.json").read_text(encoding="utf8"))
CREDIT = ("Copyright (C) 2026 mlafx. Based on Arcane Lantern's work, https://github.com/ArcaneLantern (A7S III open gate test kit); "
          "see NOTICE. (2026-12-13, 29.97p contribution)")
STATUS = ("RAN ON A CAMERA (apply only): T5 (form apply4224_30: after H5, with F19) on one A7S III 5.01, NTSC (59.94 Hz system), on "
          "2026-12-13: XAVC S 4K 4:2:2 10-bit clips of 4224 x 2816 at 29.97p; the camera was put back by a battery pull. Built from the "
          "firmware files and emulated offline (level 5/6). NOT run on a camera: T6 (put back), the 50 Hz system record (design_50, PAL "
          "25p; in no library), XAVC HS 4K at 29.97p, the 300 Mbps encoder side (W19)")
I24, I30 = 12, 10
STRIDE = {0xc7042c: 8, 0xc70ed4: 12, 0xc70ed8: 12, 0xc71864: 16, 0xc71868: 16, 0xc71b78: 28, 0xd67dda: 38, 0xd67de2: 38, 0xd683ce: 38,
          0xd683d2: 38, 0xd683d6: 38, 0xd68890: 14, 0xd68894: 14, 0xc707ba: 20, 0xc707c6: 20}
G24, G30 = 0xc18026, 0xc1800e
T30, TB30, L30 = 0xc71114, 0xc714d4, 0xd68ace
RATIO = (27, 32)                       # ogh2816_s3_v1's stored record +0x6/+0x7 (v5: 16/19)


def trow(h, v, p, e):
    return struct.pack("<III", h, v, 1 | p << 8 | e << 16) * 2


def check_rule(h, v, p, e, units):
    assert v % 4 == 0 and p % 2 == 1 and v % p == 0 and e < p, (h, v, p, e)
    assert h * v + (v // p) * e == units, (h, v, p, e, units)


TIM = (313, 3828, 29, 23)
TIM_B = (313, 4600, 23, 1)
check_rule(*TIM, 1201200)
check_rule(*TIM_B, 1440000)
L_NEW = struct.pack("<HHHH", TIM[1] // 4 - 23, TIM_B[1] // 4 - 23, 728, 728)


def timing_entry(t, units, system):
    return {"hmax": t[0], "vmax": t[1], "p": t[2], "e": t[3], "units": units, "fps": round(36e6 / units, 6), "system": system}


def calc(patches, idx, system):
    uc, _ = E.build(patches)
    rec, seen = E.run_mode(uc, idx, system, 0)
    assert not seen, "the calculator logged an error"
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=FW.DESIGNS)
    args = ap.parse_args()
    img = FW.fw_bytes("cpapp-b.bin")
    rd = lambda a, n: img[a - E.BASE:a - E.BASE + n]
    assert OGH["artifact_sha256"] == V5["artifact_sha256"] and OGH["mode_id"] == "0x8c0" and OGH["mode_index"] == I24
    findings = {}

    # 1. ogh2816's sensor cells against v5's
    S = lambda d: {p["addr"]: (p["old"], p["new"]) for p in d["patches"] if p["kind"] == "S"}
    R = lambda d: {p["addr"]: (p["old"], p["new"]) for p in d["patches"] if p["kind"] == "R"}
    s_ogh, s_v5 = S(OGH), S(V5)
    assert len(s_ogh) == 19 and set(s_ogh) == set(s_v5)
    findings["sensor_cells_identical_to_v5"] = s_ogh == s_v5
    r_ogh, r_v5 = R(OGH), R(V5)
    assert sorted(r_ogh) == sorted(r_v5) == ["0xbcfff8", "0xbd0bb0"]
    findings["picture_records"] = {a: {"same_stock_as_v5": r_ogh[a][0] == r_v5[a][0], "same_new_as_v5": r_ogh[a][1] == r_v5[a][1],
                                       "bytes": len(r_ogh[a][0]) // 2,
                                       "bytes_differing_from_v5_new": sum(x != y for x, y in zip(bytes.fromhex(r_ogh[a][1]), bytes.fromhex(r_v5[a][1])))}
                                   for a in r_ogh}
    for a, (old, _new) in r_ogh.items():
        assert rd(int(a, 16), len(old) // 2) == bytes.fromhex(old), a
    rv5, rogh = bytes.fromhex(V5["stored_record"]["design"]), bytes.fromhex(OGH["stored_record"]["design"])
    findings["stored_0x8c0_record_ogh_vs_v5"] = [(hex(i), rogh[i], rv5[i]) for i in range(E.REC_SIZE) if rogh[i] != rv5[i]]

    # 2. the 0x820 cells, derived from ogh2816's 0x8c0 cells (the same rule as make_30p.py)
    patches = []
    for p in OGH["patches"]:
        if p["kind"] != "S":
            continue
        a = int(p["addr"], 16)
        old, new = bytes.fromhex(p["old"]), bytes.fromhex(p["new"])
        if a in STRIDE:
            a30 = a - (I24 - I30) * STRIDE[a]
            assert rd(a30, len(old)) == old, hex(a30)
            patches.append({"kind": "S", "addr": hex(a30), "old": old.hex(), "new": new.hex(), "from_ogh2816": p["addr"], "note": p["note"],
                            "where": "file"})
        elif a == G24:
            assert struct.unpack_from("<H", img, 0xc18004 - E.BASE)[0] == 0x820 and rd(G30, 2) == old
            patches.append({"kind": "S", "addr": hex(G30), "old": old.hex(), "new": new.hex(), "from_ogh2816": p["addr"],
                            "note": "G geometry row of 0x820: V offset 220 -> 0", "where": "file"})
    patches.append({"kind": "S", "addr": hex(T30), "old": rd(T30, 24).hex(), "new": trow(*TIM).hex(),
                    "note": "T.tim, 59.94 system: 266, 4508, P161, E74 -> %d, %d, P%d, E%d (29.9700 fps)" % TIM, "where": "file"})
    patches.append({"kind": "S", "addr": hex(TB30), "old": rd(TB30, 24).hex(), "new": trow(*TIM_B).hex(),
                    "note": "T.tim_b, 50 system: 268, 5364, P149, E68 -> %d, %d, P%d, E%d (25.0000 fps)" % TIM_B, "where": "file"})
    patches.append({"kind": "S", "addr": hex(L30), "old": rd(L30, 8).hex(), "new": L_NEW.hex(),
                    "note": "L read-out: frame-length fields 1104, 1318 -> %d, %d (VMAX/4-23); rows 728" % struct.unpack("<HH", L_NEW[:4]),
                    "where": "file"})
    assert len(patches) == 19
    key = lambda p: (p["kind"], p["addr"], p["old"], p["new"])
    findings["0x820_sites_identical_to_ogsq30"] = sorted(map(key, patches)) == sorted(map(key, OGSQ30["patches"]))

    raw30 = [(int(p["addr"], 16), bytes.fromhex(p["new"])) for p in patches]
    raw_ogh = [(int(p["addr"], 16), bytes.fromhex(p["new"])) for p in OGH["patches"]]     # ogh2816 applied in full (S + R)
    stock = calc([], I30, 0)
    assert stock.hex() == json.loads(E.REF.read_text(encoding="utf8"))["emulated_stock_records"]["0x820"]
    recs, checks = {}, {}
    for system in (0, 1):
        only = calc(raw30, I30, system)                      # 0x820 cells alone
        full = calc(raw_ogh + raw30, I30, system)            # the camera state after H5 + this step
        checks["0x820_system%d_cells_only_eq_with_ogh2816_applied" % system] = only == full
        rec = bytearray(full)
        rec[6], rec[7] = RATIO                               # set by the design, not by the calculator (as ogh2816_s3_v1)
        recs[system] = bytes(rec)
        prev = bytes.fromhex(OGSQ30["stored_record"]["design_59_94" if system == 0 else "design_50"])
        checks["0x820_system%d_diff_vs_ogsq30" % system] = [(hex(i), recs[system][i], prev[i]) for i in range(E.REC_SIZE) if recs[system][i] != prev[i]]
    # 3. reproduction: ogh2816's patches -> 0x8c0 record vs ogh2816's design record
    r8c0 = calc(raw_ogh, I24, 0)
    d = [(hex(i), r8c0[i], rogh[i]) for i in range(E.REC_SIZE) if r8c0[i] != rogh[i]]
    checks["0x8c0_ogh2816_reproduction_diff (emulated, design)"] = d
    r8c0_v5 = calc([(int(p["addr"], 16), bytes.fromhex(p["new"])) for p in V5["patches"]], I24, 0)
    checks["0x8c0_v5_patches_vs_ogh_patches_calc_equal"] = r8c0 == r8c0_v5
    # 4. the 0x8c0 record must not change through this step's cells (the calculator per mode reads its own row)
    checks["0x8c0_record_unchanged_by_0x820_cells"] = calc(raw_ogh + raw30, I24, 0) == r8c0
    findings.update(checks)

    diff = lambda r: [hex(i) for i in range(E.REC_SIZE) if stock[i] != r[i]]
    out = {"design": NAME,
           "build": "a7s3_501",
           "camera": "ILCE-7SM3 (A7S III), firmware 5.01",
           "title": "ogh2816_s3_v1's sensor side for drive mode 0x820 (29.97p in the 59.94 Hz system, 25p in the 50 Hz system) in the "
                    "4224 x 2816 state: ogsq30_s3_draft's 0x820 cells (ogh2816's cells are v5's) with ogh2816's picture records required "
                    "and the stored record's vertical sampling ratio 27/32 (DRAFT label kept: the libraries carry it)",
           "status": STATUS,
           "credit": CREDIT,
           "artifact": "cpapp-b.bin",
           "artifact_sha256": FW.SHA256["cpapp-b.bin"],
           "generated_by": "windows/tools/modding/s3/make_oghx30.py (record: emu_records.py); header: gen_oghx30_write.py",
           "steps": {"apply": "T5", "put_back": "T6", "header": "expected_sites_%s.h" % NAME, "forms": "apply4224_30 / putback4224_30"},
           "mode_id": "0x820", "mode_index": I30,
           "pairs_with": "ogh2816_s3_v1 (H5): shares its two picture records, which must hold ogh2816's new bytes",
           "timing": {"tim": timing_entry(TIM, 1201200, "59.94 system"), "tim_b": timing_entry(TIM_B, 1440000, "50 system")},
           "summary": {"sites": len(patches), "bytes": sum(len(p["old"]) // 2 for p in patches), "sensor_cells": len(patches),
                       "required_records": len(r_ogh)},
           "required_sites": [{"addr": a, "bytes": r_ogh[a][1], "stock": r_ogh[a][0], "from": "ogh2816_s3_v1 kind R"} for a in sorted(r_ogh)],
           "patches": patches,
           "stored_record": {"address": hex(E.RECORDS + I30 * E.REC_SIZE), "stock": stock.hex(),
                             "design": recs[0].hex(),
                             "design_system": "59.94 (the record T5 writes; design_50 is in no library)",
                             "design_59_94": recs[0].hex(), "design_50": recs[1].hex(),
                             "ratio_6_7": list(RATIO),
                             "offsets_that_differ": diff(recs[0]),
                             "offsets_that_differ_59_94": diff(recs[0]), "offsets_that_differ_50": diff(recs[1])},
           "findings": findings}
    path = args.out_dir / f"{NAME}.json"
    FW.write_utf8_lf(path, json.dumps(out, indent=1) + "\n")
    print("wrote", path)
    print(json.dumps(findings, indent=1))
    print("record offsets that differ (59.94): %d, (50): %d" % (len(out["stored_record"]["offsets_that_differ_59_94"]),
                                                               len(out["stored_record"]["offsets_that_differ_50"])))


if __name__ == "__main__":
    main()
