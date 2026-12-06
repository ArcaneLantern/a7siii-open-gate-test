# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
"""Write s3_expected.h for s3read.c from the A7S III 5.01 files and the three port designs.

  work/venv/Scripts/python.exe -I -B gen_s3.py

Everything the helper compares against is taken here from the extracted 5.01 update and from
modding/designs/{ogsq_s3_v5, outsz2560_s3_v1, ogfile2560_hs_s_s3_v2}.json; the helper holds no other constant
about the camera except the addresses listed at the top of this file. Read-only on the inputs.
"""
import hashlib
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
EX = ROOT / "work/extracted/a7s3_501/0700_part_image/dev"
GHIDRA_TARGETS = Path(os.environ.get("A7S3_FW_DIR") or (HERE.parents[5] / "firmwares/a7siii/ghidra_targets"))
DES = ROOT / "modding/designs"
BASE = 0x108000
LABEL = "s3read_v9"


def fw_bytes(rel):
    p = EX / rel
    return (p if p.is_file() else GHIDRA_TARGETS / Path(rel).name).read_bytes()


def write_utf8_lf(path, text):
    with open(path, "w", encoding="utf8", newline="\n") as fh:
        fh.write(text)
CP_LO, CP_HI = 0xC0000, 0x2100000                     # coprocessor addresses a read may have: its logs (tomco.txt), image and RAM tables
AVCAM_PHYS, AVCAM_RESERVE = 0x401000000, "@0x401000000"   # as on the A7 IV (memrsv=0x01000000@0x401000000:ex); checked on the camera before any read
ID_FILES = {"/libmpr.so": "nflasha15/lib/libmpr.so", "/libsencore.so": "nflasha15/lib/libsencore.so", "/libJiritsu.so": "nflasha15/lib/libJiritsu.so"}
ID_PAGES = (0x128000, 0x4A8000, 0x86D000, 0xB11000)   # code pages (0x86d000 holds the sensor object's set-up) and a constant-data page
DUMP_RANGES = (("shadow", 0x1019000, 2), ("matrix", 0xF2E000, 3), ("sizetable", 0x13EC000, 1), ("records", 0x1FE0000, 4),
               ("kprint", 0xE0000, 32), ("bootlog", 0xC0000, 8),
               # v3, after the first write test: where the second scaler's numbers live. Addresses by the code that builds them, against
               # the A7 IV's (modding/A7S3_PORT.md section 13): the camera core's saved records 0x11a3190 / 0x11a31c8 and its context
               # just after them (A7 IV 0x11cf800, 0x11cf838, context 0x11d0680), the resize working structure 0x11b5c40 (0x11e1510),
               # the resize result, division block 0x1400888 and module settings 0x1401ff8 (0x145091c, 0x1450d70, 0x1452488), and the
               # write-buffer ring 0x119a208 (0x11c6878)
               ("context", 0x11A3000, 4), ("resizework", 0x11B5000, 1), ("resizestate", 0x13FF000, 4), ("wbuf", 0x119A000, 2),
               # v8, after the first screen test (modding/A7S3_PORT.md section 27): the display code page with the fit-mode tables 0x1e4c78
               # and the picture-ratio constants 0x1e4f98, the frame widgets' rectangle tables 0xd4d744.., and the page with the panel-type
               # bytes the panel's aspect code is taken from (rear panel 0x14b9600, viewfinder 0x14b9730; 0x5f4e04, 0x5f4e16)
               ("display", 0x1E4000, 1), ("frametab", 0xD4D000, 1), ("paneltype", 0x14B9000, 1))


def c_bytes(b):
    return "{" + ",".join(str(x) for x in b) + "}"


def main():
    cp = fw_bytes("nflasha8/cpapp-b.bin")
    av = fw_bytes("nflasha3/av-cam.bin")
    lm = fw_bytes("nflasha15/lib/libmpr.so")
    og = json.loads((DES / "ogsq_s3_v5.json").read_text(encoding="utf8"))
    oz = json.loads((DES / "outsz2560_s3_v1.json").read_text(encoding="utf8"))
    fl = json.loads((DES / "ogfile2560_hs_s_s3_v2.json").read_text(encoding="utf8"))
    assert og["artifact_sha256"] == hashlib.sha256(cp).hexdigest()
    assert fl["artifact_sha256"] == {"libmpr.so": hashlib.sha256(lm).hexdigest(), "av-cam.bin": hashlib.sha256(av).hexdigest()}
    out, blobs = [], []

    def blob(b):
        blobs.append(f"static const unsigned char B{len(blobs)}[] = {c_bytes(b)};")
        return f"B{len(blobs) - 1}"

    out.append(f'#define S3_LABEL "{LABEL}"\n#define CP_LO {CP_LO:#x}U\n#define CP_HI {CP_HI:#x}U\n#define AVCAM_PHYS {AVCAM_PHYS:#x}UL\n'
               f'#define AVCAM_RESERVE "{AVCAM_RESERVE}"')
    out.append("struct id_file { const char *name; unsigned char sha256[32]; };\nstruct id_page { unsigned int address; unsigned char sha256[32]; };\n"
               "struct cp_site { const char *name; unsigned int address, length; const unsigned char *stock, *target; int soft; };\n"
               "struct mp_site { unsigned long offset; unsigned int length; const unsigned char *stock, *target; };\n"
               "struct av_guard { const char *name; unsigned long offset; unsigned int length; unsigned char sha256[32]; };\n"
               "struct dump_range { const char *name; unsigned int address, pages; };")
    rows = [f'    {{"{n}", {c_bytes(hashlib.sha256(fw_bytes(p)).digest())}}},' for n, p in ID_FILES.items()]
    out.append("static const struct id_file id_files[] = {\n" + "\n".join(rows) + "\n};")
    rows = [f"    {{{a:#x}, {c_bytes(hashlib.sha256(cp[a - BASE:a - BASE + 4096]).digest())}}}," for a in ID_PAGES]
    out.append("static const struct id_page id_pages[] = {\n" + "\n".join(rows) + "\n};")
    # ---- coprocessor sites
    sites = []
    for p in og["patches"]:
        a, old, new = int(p["addr"], 16), bytes.fromhex(p["old"]), bytes.fromhex(p["new"])
        assert cp[a - BASE:a - BASE + len(old)] == old and len(old) == len(new)
        name = p["note"].split(" ")[0] if p["kind"] == "S" else ("record_left" if "left" in p["note"] else "record_right")
        sites.append((name, a, old, new, 0))
    sr = og["stored_record"]
    # soft: the camera fills parts of this record at run time, so it need not equal the emulated one; reported, not counted
    sites.append(("stored_record", int(sr["address"], 16), bytes.fromhex(sr["stock"]), bytes.fromhex(sr["design"]), 1))
    for s in oz["sites"]:                                 # soft: the size table is zero until a movie mode has run
        sites.append(("outsize", int(s["ram_address"], 16), bytes.fromhex(s["old"]), bytes.fromhex(s["new"]), 1))
    for k, g in enumerate(oz["guards"]):
        sites.append((f"outsize_guard{k}", int(g["ram_address"], 16), bytes.fromhex(g["bytes"]), None, 1))
    rows = []
    for name, a, old, new, soft in sites:
        assert CP_LO <= a and a + len(old) <= CP_HI and len(old) <= 3072
        rows.append(f'    {{"{name}", {a:#x}, {len(old)}, {blob(old)}, {blob(new) if new is not None else "0"}, {soft}}},')
    out.append("static const struct cp_site cp_sites[] = {\n" + "\n".join(rows) + "\n};")
    # ---- main-processor sites
    lmr, avr, av_hi = [], [], 0
    for p in fl["patches"]:
        o, old, new = int(p["file_off"], 16), bytes.fromhex(p["old"]), bytes.fromhex(p["new"])
        src = lm if p["binary"] == "libmpr.so" else av
        assert src[o:o + len(old)] == old
        (lmr if p["binary"] == "libmpr.so" else avr).append(f"    {{{o:#x}UL, {len(old)}, {blob(old)}, {blob(new)}}},")
        if p["binary"] == "av-cam.bin":
            av_hi = max(av_hi, o + len(old))
    out.append("static const struct mp_site lm_sites[] = {\n" + "\n".join(lmr) + "\n};")
    out.append("static const struct mp_site av_sites[] = {\n" + "\n".join(avr) + "\n};")
    # guards: pieces of av-cam.bin's tables that no site touches (unit-type rows 0-2; clip-format rows 2-7; the first four descriptors).
    # v1 also hashed the file's first 4,096 bytes; on the camera that page is not as in the file (first A7S III run, 2026-11-21: the only
    # place that differed, and the reason for a NOT READY verdict on a stock camera), so it is no longer a guard and no longer mapped.
    guards = (("unit_rows_0_2", 0x38389C + 0xA02C, 0x30), ("clip_rows_2_7", 0x38BBDC + 0x20, 0x60), ("descriptors_0_3", 0x38393C + 0xA02C, 4 * 0x90))
    spans = [(int(p["file_off"], 16), len(p["old"]) // 2) for p in fl["patches"] if p["binary"] == "av-cam.bin"]
    rows = []
    for name, o, n in guards:
        assert all(o + n <= so or so + sn <= o for so, sn in spans), name
        rows.append(f'    {{"{name}", {o:#x}UL, {n}, {c_bytes(hashlib.sha256(av[o:o + n]).digest())}}},')
        av_hi = max(av_hi, o + n)
    out.append("static const struct av_guard av_guards[] = {\n" + "\n".join(rows) + "\n};")
    av_lo = min([so for so, _ in spans] + [o for _, o, _ in guards]) & ~0xFFF
    out.append(f"#define AV_LO {av_lo:#x}UL\n#define AV_HI {av_hi:#x}UL")
    rows = [f'    {{"{n}", {a:#x}, {k}}},' for n, a, k in DUMP_RANGES]
    assert all(CP_LO <= a and a + 4096 * k <= CP_HI for _, a, k in DUMP_RANGES)
    out.append("#if DUMP\nstatic const struct dump_range dump_ranges[] = {\n" + "\n".join(rows) + "\n};\n#endif")
    text = ("/* Generated by gen_s3.py from the A7S III 5.01 files and the port designs. Do not edit. */\n#ifndef DUMP\n#define DUMP 0\n#endif\n"
            + "\n".join(blobs) + "\n" + "\n".join(out) + "\n")
    write_utf8_lf(HERE / "s3_expected.h", text)
    facts = {"label": LABEL, "cp_lo": CP_LO, "cp_hi": CP_HI, "avcam_phys": AVCAM_PHYS, "avcam_reserve": AVCAM_RESERVE,
             "id_files": {n: hashlib.sha256(fw_bytes(p)).hexdigest() for n, p in ID_FILES.items()},
             "id_pages": {hex(a): hashlib.sha256(cp[a - BASE:a - BASE + 4096]).hexdigest() for a in ID_PAGES},
             "cp_sites": [{"name": n, "address": hex(a), "length": len(o), "soft": s} for n, a, o, _, s in sites],
             "lm_sites": len(lmr), "av_sites": len(avr), "av_guards": [g[0] for g in guards], "dump_ranges": [[n, hex(a), k] for n, a, k in DUMP_RANGES],
             "designs": {d["design"]: hashlib.sha256((DES / (d["design"] + ".json")).read_bytes()).hexdigest() for d in (og, oz, fl)}}
    write_utf8_lf(HERE / "s3_expected.json", json.dumps(facts, indent=1) + "\n")
    # ---- what the PC needs to read a dump without the firmware files: the register matrix, the column map, the mode ids, the emulated records
    emu_path = ROOT / "evidence/a7s3/drvparam_stock_a7s3_501.json"
    if emu_path.is_file():
        import struct
        M, CM, IDS, RECS, REC = 0xF2EB78, 0xC703CC, 0xC70624, 0x1FE0504, 0x15C
        matrix, k = [], 0
        while struct.unpack_from("<I", cp, M - BASE + 16 * k)[0]:
            matrix.append([struct.unpack_from("<I", cp, M - BASE + 16 * k)[0], cp[M - BASE + 16 * k + 4:M - BASE + 16 * k + 16].hex()])
            k += 1
        emu = json.loads(emu_path.read_text(encoding="utf8"))["modes"]
        ref = {"about": "A7S III 5.01 reference data for reading an s3read dump; from cpapp-b.bin and build/emu_drvparam.py", "matrix_address": hex(M),
               "matrix": matrix, "column_map": [list(struct.unpack_from("<2I", cp, CM - BASE + 8 * i)) for i in range(40)],
               "mode_ids": [hex(x) for x in struct.unpack_from("<40I", cp, IDS - BASE)], "records_address": hex(RECS), "record_size": REC,
               "emulated_stock_records": {m: v["record"] for m, v in emu.items()}, "size_table_address": "0x13ec2ac",
               "stored_record_design": {"mode": "0x8c0", "index": og["mode_index"], "stock": sr["stock"], "design": sr["design"]}}
        assert len(matrix) == 489 and len(ref["emulated_stock_records"]) == 40
        write_utf8_lf(HERE / "s3_reference.json", json.dumps(ref) + "\n")
    print(f"s3_expected.h: {len(sites)} coprocessor sites, {len(lmr)} libmpr sites, {len(avr)} av-cam sites, {len(text)} bytes of header")


if __name__ == "__main__":
    main()
