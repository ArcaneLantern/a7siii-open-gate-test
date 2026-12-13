# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 mlafx
# Based on Arcane Lantern's work, https://github.com/ArcaneLantern (A7S III open gate test kit); see NOTICE.
# (2026-12-13, 29.97p contribution) Derives drive mode 0x820's sensor side from the kit's design ogsq_s3_v5.
"""Write the sensor-side design ogsq30_s3_draft (steps P5 / P6) into modding/designs/.

  macos/.venv/bin/python -I -B windows/tools/modding/s3/make_30p.py [--out-dir DIR]

Derives the sensor-table changes for drive mode 0x820 (4K 29.97p in the 59.94 Hz system, 25p in the 50 Hz system) from ogsq_s3_v5's
changes to 0x8c0, and computes 0x820's stored drive-parameter record with the camera's own calculator (emu_records.py, needs unicorn).
The header P5 / P6 are built from is written by gen_ogsq30_write.py from this file.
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

NAME = "ogsq30_s3_draft"
V5 = json.loads((FW.DESIGNS / "ogsq_s3_v5.json").read_text(encoding="utf8"))
I24, I30 = 12, 10
STRIDE = {0xc7042c: 8, 0xc70ed4: 12, 0xc70ed8: 12, 0xc71864: 16, 0xc71868: 16, 0xc71b78: 28, 0xd67dda: 38, 0xd67de2: 38, 0xd683ce: 38,
          0xd683d2: 38, 0xd683d6: 38, 0xd68890: 14, 0xd68894: 14, 0xc707ba: 20, 0xc707c6: 20}
G24, G30 = 0xc18026, 0xc1800e          # geometry rows are keyed by mode id (0x820's row id at 0xc18004)
T30, TB30, L30 = 0xc71114, 0xc714d4, 0xd68ace
CREDIT = ("Copyright (C) 2026 mlafx. Based on Arcane Lantern's work, https://github.com/ArcaneLantern (A7S III open gate test kit); "
          "see NOTICE. (2026-12-13, 29.97p contribution)")
STATUS = ("RAN ON A CAMERA (apply only): P5 (form apply30: after L5, L16, L19 and the screen steps, with Q19) on one A7S III 5.01, NTSC "
          "(59.94 Hz system), on 2026-12-13: XAVC S 4K 4:2:2 10-bit clips of 3840 x 2560 at 29.97p; the camera was put back by a battery "
          "pull. Built from the firmware files and emulated offline (level 5/6). NOT run on a camera: P6 (put back), the 50 Hz system "
          "record (design_50, PAL 25p; in no library), XAVC HS 4K at 29.97p")


def trow(h, v, p, e):
    return struct.pack("<III", h, v, 1 | p << 8 | e << 16) * 2


def check_rule(h, v, p, e, units):
    assert v % 4 == 0 and p % 2 == 1 and v % p == 0 and e < p, (h, v, p, e)
    assert h * v + (v // p) * e == units, (h, v, p, e, units)


def timing_entry(t, units, system):
    return {"hmax": t[0], "vmax": t[1], "p": t[2], "e": t[3], "units": units, "fps": round(36e6 / units, 6), "system": system}


TIM = (313, 3828, 29, 23)              # 29.97p: 1,201,200 units of 1/36 MHz
TIM_B = (313, 4600, 23, 1)             # 25p: 1,440,000 units
check_rule(*TIM, 1201200)
check_rule(*TIM_B, 1440000)
L_NEW = struct.pack("<HHHH", TIM[1] // 4 - 23, TIM_B[1] // 4 - 23, 728, 728)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=FW.DESIGNS)
    args = ap.parse_args()
    img = FW.fw_bytes("cpapp-b.bin")
    assert V5["artifact_sha256"] == FW.SHA256["cpapp-b.bin"]
    rd = lambda a, n: img[a - E.BASE:a - E.BASE + n]
    patches = []
    for p in V5["patches"]:
        if p["kind"] != "S":
            continue
        a = int(p["addr"], 16)
        old, new = bytes.fromhex(p["old"]), bytes.fromhex(p["new"])
        if a in STRIDE:
            a30 = a - (I24 - I30) * STRIDE[a]
            assert rd(a30, len(old)) == old, hex(a30)
            patches.append({"kind": "S", "addr": hex(a30), "old": old.hex(), "new": new.hex(), "from_v5": p["addr"], "note": p["note"],
                            "where": "file"})
        elif a == G24:
            assert struct.unpack_from("<H", img, 0xc18004 - E.BASE)[0] == 0x820 and rd(G30, 2) == old
            patches.append({"kind": "S", "addr": hex(G30), "old": old.hex(), "new": new.hex(), "from_v5": p["addr"],
                            "note": "G geometry row of 0x820: V offset 220 -> 0", "where": "file"})
    patches.append({"kind": "S", "addr": hex(T30), "old": rd(T30, 24).hex(), "new": trow(*TIM).hex(),
                    "note": "T.tim, 59.94 system: 266, 4508, P161, E74 -> %d, %d, P%d, E%d (29.9700 fps)" % TIM, "where": "file"})
    patches.append({"kind": "S", "addr": hex(TB30), "old": rd(TB30, 24).hex(), "new": trow(*TIM_B).hex(),
                    "note": "T.tim_b, 50 system: 268, 5364, P149, E68 -> %d, %d, P%d, E%d (25.0000 fps)" % TIM_B, "where": "file"})
    patches.append({"kind": "S", "addr": hex(L30), "old": rd(L30, 8).hex(), "new": L_NEW.hex(),
                    "note": "L read-out: frame-length fields 1104, 1318 -> %d, %d (VMAX/4-23); rows 618 -> 728" % struct.unpack("<HH", L_NEW[:4]),
                    "where": "file"})
    raw = [(int(p["addr"], 16), bytes.fromhex(p["new"])) for p in patches]
    recs = {}
    for system in (0, 1):
        uc, _ = E.build(raw)
        rec, seen = E.run_mode(uc, I30, system, 0)
        assert not seen, "the calculator logged an error"
        rec = bytearray(rec)
        rec[6], rec[7] = 16, 19              # vertical sampling ratio, as ogsq_s3_v5 (set by the design, not by the calculator)
        recs[system] = bytes(rec)
    uc, _ = E.build([])
    stock = E.run_mode(uc, I30, 0, 0)[0]
    ref = json.loads(E.REF.read_text(encoding="utf8"))["emulated_stock_records"]["0x820"]
    assert stock.hex() == ref
    r_v5 = {p["addr"]: (p["old"], p["new"]) for p in V5["patches"] if p["kind"] == "R"}
    assert sorted(r_v5) == ["0xbcfff8", "0xbd0bb0"]
    diff = lambda r: [hex(i) for i in range(len(stock)) if stock[i] != r[i]]
    out = {"design": NAME,
           "build": "a7s3_501",
           "camera": "ILCE-7SM3 (A7S III), firmware 5.01",
           "title": "ogsq_s3_v5's sensor side for drive mode 0x820 (4K 29.97p in the 59.94 Hz system, 25p in the 50 Hz system): v5's "
                    "sensor cells moved to 0x820's rows, a timing row for each system and the read-out row; 0x820's stored drive-parameter "
                    "record computed by the camera's own calculator (DRAFT label kept: the libraries carry it)",
           "status": STATUS,
           "credit": CREDIT,
           "artifact": "cpapp-b.bin",
           "artifact_sha256": FW.SHA256["cpapp-b.bin"],
           "generated_by": "windows/tools/modding/s3/make_30p.py (record: emu_records.py); header: gen_ogsq30_write.py",
           "steps": {"apply": "P5", "put_back": "P6", "header": "expected_sites_%s.h" % NAME, "forms": "apply30 / putback30"},
           "mode_id": "0x820", "mode_index": I30,
           "pairs_with": "ogsq_s3_v5 (shares its two picture records)",
           "timing": {"tim": timing_entry(TIM, 1201200, "59.94 system"), "tim_b": timing_entry(TIM_B, 1440000, "50 system")},
           "summary": {"sites": len(patches), "bytes": sum(len(p["old"]) // 2 for p in patches), "sensor_cells": len(patches),
                       "required_records": len(r_v5)},
           "required_sites": [{"addr": a, "bytes": r_v5[a][1], "stock": r_v5[a][0], "from": "ogsq_s3_v5 kind R"} for a in sorted(r_v5)],
           "patches": patches,
           "stored_record": {"address": hex(E.RECORDS + I30 * E.REC_SIZE), "stock": stock.hex(),
                             "design": recs[0].hex(),
                             "design_system": "59.94 (the record P5 writes; design_50 is in no library)",
                             "design_59_94": recs[0].hex(), "design_50": recs[1].hex(),
                             "offsets_that_differ": diff(recs[0]),
                             "offsets_that_differ_59_94": diff(recs[0]), "offsets_that_differ_50": diff(recs[1])}}
    path = args.out_dir / f"{NAME}.json"
    FW.write_utf8_lf(path, json.dumps(out, indent=1) + "\n")
    print("wrote %s: %d table sites; stored record: %d bytes differ from stock (59.94 system)"
          % (path, len(patches), len(out["stored_record"]["offsets_that_differ_59_94"])))
    v5 = bytes.fromhex(V5["stored_record"]["design"])
    for o in range(0, E.REC_SIZE, 4):
        if stock[o:o + 4] != recs[0][o:o + 4]:
            print("  %#05x stock %08x -> 30p %08x   (24p v5 %08x)" % (o, *(struct.unpack_from("<I", b, o)[0] for b in (stock, recs[0], v5))))


if __name__ == "__main__":
    main()
