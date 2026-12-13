# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 mlafx
# Based on Arcane Lantern's work, https://github.com/ArcaneLantern (A7S III open gate test kit); see NOTICE.
# (2026-12-13, 29.97p contribution)
# Runs the A7S III 5.01 camera's own drive-parameter record calculator (cpapp-b.bin 0x33625c, the sensor object's virtual method +0xc)
# in Unicorn, on stock or patched tables, the way the kit's author describes computing ogsq_s3_v5's stored record. Reads the firmware file
# only; sends nothing anywhere. Used by make_30p.py and make_oghx30.py.
"""macos/.venv/bin/python -I -B windows/tools/modding/s3/emu_records.py [--patch ADDR=HEX ...] [--system 0|1] [--modes 0x820,0x8c0] [--x N] [--trace]"""
import argparse
import json
import struct
import sys
from pathlib import Path

from unicorn import UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_UNMAPPED, UC_HOOK_CODE, Uc, UcError
from unicorn.arm_const import UC_ARM_REG_C1_C0_2, UC_ARM_REG_FPEXC, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fw_s3_501 as FW  # noqa: E402

CP = FW.fw_path("cpapp-b.bin")             # A7S3_CPAPP_B / A7S3_FW_DIR, else windows/work/extracted/... (fw_s3_501.py)
REF = FW.REF
BASE = 0x108000
RECORDS, REC_SIZE, NMODES = 0x1fe0504, 0x15c, 40
CALC = 0x33625c                        # virtual method +0xc of the sensor object (vtable 0xc71eb0)
LOG = 0x9faa12                         # the firmware's log print: stubbed
OBJ, STACK, RET = 0x3f000000, 0x3f800000, 0x3ff00000
# The object as the constructor builds it (0x86d716 -> 0x86eb40 -> 0x86f5e8): field offset -> value
FIELDS = {0x0: 0xc71eb0, 0x4: NMODES, 0x8: 0xc70624, 0x10: RECORDS, 0x14: 0xc706c4, 0x18: 0xd67bfc, 0x1c: 0xc71a24, 0x20: 0xd687e0,
          0x24: 0xc709e4, 0x28: 0xc70e44, 0x2c: 0xc71024, 0x30: 0xc713e4, 0x34: 0xd67c00, 0x38: 0xd681f0, 0x3c: 0xc717a4,
          0x40: 0xc71e84, 0x44: 0xd68a10}


def build(patches):
    img = bytearray(FW.fw_bytes("cpapp-b.bin"))
    for addr, data in patches:
        o = addr - BASE
        img[o:o + len(data)] = data
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    top = (BASE + len(img) + 0xfffff) & ~0xfffff
    uc.mem_map(0, 0x4000000)                        # image, its zero tail and the run-time data it addresses (records at 0x1fe0504)
    uc.mem_write(BASE, bytes(img))
    for a in (OBJ, STACK - 0x100000, RET):
        uc.mem_map(a, 0x100000)
    uc.mem_write(RET, b"\x70\x47" * 8)            # bx lr: the return trap
    uc.reg_write(UC_ARM_REG_C1_C0_2, uc.reg_read(UC_ARM_REG_C1_C0_2) | (0xf << 20))   # CPACR: VFP/NEON access
    uc.reg_write(UC_ARM_REG_FPEXC, 0x40000000)                                          # FPEXC.EN
    return uc, top


def run_mode(uc, idx, system, x, trace=False):
    obj = bytearray(0x800)
    for off, val in FIELDS.items():
        struct.pack_into("<I", obj, off, val)
    obj[0xc] = system
    uc.mem_write(OBJ, bytes(obj))
    timing = (FIELDS[0x2c] if system == 0 else FIELDS[0x30]) + idx * 0x18
    rec = RECORDS + idx * REC_SIZE
    sp = STACK - 0x1000
    uc.mem_write(sp, struct.pack("<II", rec, 0))
    for reg, val in ((UC_ARM_REG_R0, OBJ), (UC_ARM_REG_R1, x), (UC_ARM_REG_R2, timing), (UC_ARM_REG_R3, idx),
                     (UC_ARM_REG_SP, sp), (UC_ARM_REG_LR, RET | 1)):
        uc.reg_write(reg, val)
    seen = []

    def code(u, addr, size, _):
        if addr == LOG:
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
            seen.append("log")
        elif trace:
            print(hex(addr))
    h = uc.hook_add(UC_HOOK_CODE, code)
    try:
        uc.emu_start(CALC | 1, RET, count=2_000_000)
    except UcError as exc:
        raise SystemExit("emulation stopped at %#x: %s" % (uc.reg_read(UC_ARM_REG_PC), exc))
    finally:
        uc.hook_del(h)
    return bytes(uc.mem_read(rec, REC_SIZE)), seen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--patch", action="append", default=[], help="ADDR=HEX, applied to the image before the run")
    ap.add_argument("--system", type=int, default=0, help="0 = 59.94 Hz tables, 1 = 50 Hz")
    ap.add_argument("--modes", default="all")
    ap.add_argument("--x", type=lambda s: int(s, 0), default=0)
    ap.add_argument("--compare", action="store_true", help="compare every mode with s3_reference.json's emulated stock records")
    ap.add_argument("--out")
    a = ap.parse_args()
    ref = json.loads(REF.read_text())
    ids = ref["mode_ids"]
    patches = [(int(p.split("=")[0], 16), bytes.fromhex(p.split("=")[1])) for p in a.patch]
    uc, _ = build(patches)
    want = ids if a.modes == "all" else a.modes.split(",")
    out = {}
    for mid in want:
        idx = ids.index(mid)
        rec, seen = run_mode(uc, idx, a.system, a.x)
        out[mid] = rec.hex()
        if a.compare:
            exp = bytes.fromhex(ref["emulated_stock_records"][mid])
            diff = [i for i in range(REC_SIZE) if rec[i] != exp[i]]
            print("%-7s idx %2d  %s%s" % (mid, idx, "EQUAL" if not diff else "%d bytes differ at %s" % (len(diff), [hex(i) for i in diff[:12]]),
                                           "  (log called)" if seen else ""))
    if a.out:
        Path(a.out).write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
