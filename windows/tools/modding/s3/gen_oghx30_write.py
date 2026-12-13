# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
# Copyright (C) 2026 mlafx (changes for 29.97p)
# Based on Arcane Lantern's work: adapted (2026-12-13, 29.97p contribution) from the kit's helper_s3/gen_s3_write.py (sites_header only).
# An adapted copy of gen_ogsq30_write.py for the 4224x2816 state at 29.97p: the proof header is ogh2816_s3_v1 (H5/H6) instead of
# ogsq_s3_v5, the design is oghx30_s3_draft.json, the required picture records are ogh2816's, and the stored record ratio is 27/32.
"""Write the level 5/6 site header of readcheck.c (the kit's helper/readcheck.c, unchanged) for oghx30_s3_draft (steps T5 / T6).

  python -I -B windows/tools/modding/s3/gen_oghx30_write.py [59_94|50] [--out-dir DIR]

  expected_sites_oghx30_s3_draft.h  written into CT6_memory_read_check/helper/ (or DIR); from modding/designs/oghx30_s3_draft.json, 59.94 Hz
                       system record by default: the 19 sensor-table sites of drive mode 0x820, written; the two picture records of ogh2816_s3_v1
                       (kind R, shared by 0x8c0 and 0x820) as REQUIRED sites (stock == changed == ogh2816_s3_v1's new bytes: never written, and
                       pass 1 stops before any write unless they already hold them); the stored record of mode 0x820 (MODE_ID defined
                       in the header, record found by id at run time).
  expected_sites_ogh2816_s3_v1.h    the kit's header, regenerated in memory exactly as gen_s3_write.py does and compared with the kit's copy in
                       helper/ (proof of this generator); not written.
The header's comment lines name this generator and this design (A7S III 5.01, drive mode 0x820) and the camera status; they are
comments only, so the libraries built from the header do not depend on them.
Every stock byte of a table site is compared with cpapp-b.bin 5.01.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fw_s3_501 as FW  # noqa: E402

KIT_HELPER = FW.HELPER
DES = FW.DESIGNS
DRAFT = DES / "oghx30_s3_draft.json"
REF = FW.REF
CPAPP_SHA = FW.SHA256["cpapp-b.bin"]

BASE = 0x108000
IMAGE_END = 0x108000 + 16132064
REC_SIZE = 0x15C
hx = lambda b: ", ".join("0x%02x" % x for x in b)


def image():
    img = FW.fw_bytes("cpapp-b.bin")
    assert hashlib.sha256(img).hexdigest() == CPAPP_SHA, "cpapp-b.bin is not the 5.01 file"
    return img


def emit(name, head, sites, r_stock, r_new, extra_defines=()):
    """sites: sorted (addr, old, new, required). required: old == new, one array used as both stock and changed."""
    img = image()
    out = list(head)
    rows = []
    for k, (a, old, new, req) in enumerate(sites):
        assert len(old) == len(new) and image_has(img, a, old if not req else None)
        assert (old == new) if req else (old != new)
        lo, hi = a & ~63, (a + len(old) + 63) & ~63
        assert hi - lo <= 4096 and 0xB11000 <= lo and hi <= IMAGE_END, "span outside the image's constant or initialised data"
        if req:
            out.append("static const u8 site%d_req[%d] = { %s };" % (k, len(new), hx(new)))
            rows.append("    { 0x%x, %d, site%d_req, site%d_req, 0, 0 },    /* required: holds this before and after; never written */" % (a, len(old), k, k))
        else:
            for tag, data in (("old", old), ("new", new)):
                out.append("static const u8 site%d_%s[%d] = { %s };" % (k, tag, len(data), hx(data)))
            rows.append("    { 0x%x, %d, site%d_old, site%d_new, 0, 0 }," % (a, len(old), k, k))
    assert all(a + len(o) <= b for (a, o, _, _), (b, _, _, _) in zip(sites, sites[1:])), "sites overlap"
    offs = [k for k in range(REC_SIZE) if r_stock[k] != r_new[k]]
    assert len(r_stock) == len(r_new) == REC_SIZE and offs[:2] == [6, 7] and r_stock[6] == r_stock[7] == 1 and 2 < len(offs) <= 128
    out += ["static const unsigned short rec_offs[%d] = { %s };" % (len(offs), ", ".join("0x%x" % k for k in offs)),
            "static const u8 rec_stock[%d] = { %s };" % (len(offs), hx(bytes(r_stock[k] for k in offs))),
            "static const u8 rec_new[%d] = { %s };" % (len(offs), hx(bytes(r_new[k] for k in offs))),
            "#define REC_BYTES %d" % len(offs),
            '#define SITES_TEXT "%d"' % len(sites), '#define ALL_TEXT "%d"' % (len(sites) + 1)]
    out += list(extra_defines)
    out += ["/* offs: null for a site whose `length` bytes all change; else the offsets, inside `length` bytes, of the noffs bytes that change. */",
            "struct cp_site { u64 address; u32 length; const u8 *stock; const u8 *changed; const unsigned short *offs; u32 noffs; };",
            "static const struct cp_site cp_sites[] = {"] + rows + ["};"]
    return f"expected_sites_{name}.h", "\n".join(out) + "\n", len(sites), len(offs)


def image_has(img, a, data):
    return data is None or img[a - BASE:a - BASE + len(data)] == data


def kit_header(name="ogh2816_s3_v1"):
    """The kit's header, as gen_s3_write.sites_header(name) writes it."""
    d = json.loads((DES / f"{name}.json").read_text(encoding="utf8"))
    assert d["artifact_sha256"] == CPAPP_SHA and d["mode_id"] == "0x8c0"
    sites = sorted((int(p["addr"], 16), bytes.fromhex(p["old"]), bytes.fromhex(p["new"]), False) for p in d["patches"])
    head = [f"/* Generated by helper_s3/gen_s3_write.py from modding/designs/{name}.json (A7S III 5.01). Do not edit. */",
            "/* %d sites, %d bytes. Stock bytes were compared with cpapp-b.bin %s. */" % (len(sites), sum(len(o) for _, o, _, _ in sites), CPAPP_SHA[:16])]
    sr = d["stored_record"]
    return emit(name, head, sites, bytes.fromhex(sr["stock"]), bytes.fromhex(sr["design"]))


def draft_header(system="59_94"):
    name = "oghx30_s3_draft"
    d = json.loads(DRAFT.read_text(encoding="utf8"))
    v5 = json.loads((DES / "ogh2816_s3_v1.json").read_text(encoding="utf8"))   # the prerequisite is ogh2816 (named v5 below)
    assert d["mode_id"] == "0x820" and d["mode_index"] == 10 and v5["mode_id"] == "0x8c0" and v5["artifact_sha256"] == CPAPP_SHA
    ref = json.loads(REF.read_text(encoding="utf8"))
    assert ref["mode_ids"][10] == "0x820" and ref["mode_ids"][12] == "0x8c0" and ref["record_size"] == REC_SIZE
    written = [(int(p["addr"], 16), bytes.fromhex(p["old"]), bytes.fromhex(p["new"]), False) for p in d["patches"]]
    assert len(written) == 19
    # v5's picture records: required in v5's NEW state (L5 applied), never written by this step
    required = [(int(p["addr"], 16), bytes.fromhex(p["new"]), bytes.fromhex(p["new"]), True) for p in v5["patches"] if p["kind"] == "R"]
    assert len(required) == 2 and sorted(a for a, *_ in required) == [0xBCFFF8, 0xBD0BB0]
    img = image()
    for a, o, _, _ in required:                          # their stock bytes are in the file; the required bytes are v5's new ones
        p = next(p for p in v5["patches"] if int(p["addr"], 16) == a)
        assert img[a - BASE:a - BASE + len(o)] == bytes.fromhex(p["old"])
    # no 0x820 site may share a byte with any of v5's sites (they are other cells of the same tables)
    v5_spans = [(int(p["addr"], 16), int(p["addr"], 16) + len(p["old"]) // 2) for p in v5["patches"]]
    for a, o, _, _ in written:
        assert all(a + len(o) <= lo or hi <= a for lo, hi in v5_spans), hex(a)
    sites = sorted(written + required)
    sr = d["stored_record"]
    r_stock, r_new = bytes.fromhex(sr["stock"]), bytes.fromhex(sr["design_" + system])
    assert r_stock.hex() == ref["emulated_stock_records"]["0x820"], "stock record is not the reference emulation's"
    assert int.from_bytes(r_stock[0x20:0x24], "little") == 0x820 and r_new[6] == 27 and r_new[7] == 32
    assert int(sr["address"], 16) == int(ref["records_address"], 16) + 10 * REC_SIZE
    nbytes = sum(len(o) for a, o, _, r in sites if not r)
    head = ["/* SPDX-License-Identifier: GPL-3.0-only. Based on Arcane Lantern's work <https://github.com/ArcaneLantern> (A7S III open gate test kit);"
            " 29.97p contribution (2026-12-13). */",
            "/* Generated by windows/tools/modding/s3/gen_oghx30_write.py from windows/tools/modding/designs/oghx30_s3_draft.json (A7S III 5.01; %s system record)."
            " Do not edit. */"
            % system.replace("_", "."),
            "/* Drive mode 0x820 (29.97p in the 59.94 Hz system). T5 ran on one A7S III 5.01, NTSC, on 2026-12-13 (the 59.94 Hz record);"
            " T6 (put back) and the 50 Hz record have not run on a camera. %d sites: %d written (%d bytes), %d required (ogh2816_s3_v1's picture records, must hold"
            " ogh2816's bytes: run H5 first, and this step's put-back before H6). Stock bytes were compared with cpapp-b.bin %s. */"
            % (len(sites), len(written), nbytes, len(required), CPAPP_SHA[:16])]
    extra = ["#define MODE_ID 0x820U", '#define MODE_TEXT "0x820"']   # DESIGN_LABEL "oghx30_s3_draft" comes from the build command
    return emit(name, head, sites, r_stock, r_new, extra)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("system", nargs="?", default="59_94", choices=("59_94", "50"))
    ap.add_argument("--out-dir", type=Path, default=KIT_HELPER)
    args = ap.parse_args()
    name, text, n, r = kit_header()
    same = text.encode("utf8") == (KIT_HELPER / name).read_bytes()
    print("%s (regenerated in memory):" % name, n, "sites,", r, "record bytes; identical to the kit's copy:", same)
    if not same:
        sys.exit(1)
    name, text, n, r = draft_header(args.system)
    path = args.out_dir / name
    FW.write_utf8_lf(path, text)
    print("design:", path, n, "sites,", r, "record bytes")


if __name__ == "__main__":
    main()
