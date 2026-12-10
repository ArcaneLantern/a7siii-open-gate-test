"""Generate A7S III 5.01 De-Squeeze AF & 1.7x Anamorphic RAM patch designs and C headers.

Status: OFFLINE-EMULATED ONLY -- NOT YET RUN ON PHYSICAL HARDWARE.

Ported from ZV-E1 PR #54 (dsq_af + 1.7x ratio):
  1. desqueeze_af_s3_v1 (steps d43 check / d44 apply / d45 putback):
     - Fixes cpActAfWindow (0x12853c) and cpActTrackingFrame (0x129934) focus/tracking frame
       validation under de-squeezed preview and 3:2 HDMI framing (r6 == 2).
     - Cave at 0x00AE39A0..0x00AE3B40 (pre-guard 0x00AE3990).
  2. anamorphic_17x_s3_v1 (steps d46 check / d47 apply / d48 putback):
     - Verified S3 5.01 cpapp-b.bin stock ALREADY includes 4 ratio slots:
       1=1.3x, 2=1.5x, 3=1.8x, 4=2.0x. Only 1.7x (slot 5) is non-stock.
     - Expands SetDeSqueeze (0x60be74: cmp r1, #5 -> #6) and hooks desqueeze_ratio (0x1e4e74)
       and hdmi_desqueeze_ratio (0x1e5378) to add code 5 = 1.7x (45/136 on 16:9, 20/51 on 3:2,
       90/289 on 17:9) with runtime 3:2/open-gate detection, preserving all 4 stock codes.
     - Cave at 0x00AE3B50..0x00AE3CF0 (pre-guard 0x00AE3B40), disjoint from hdmi32_pro_s3_v1 (0xae2f70..0xae3180),
       brawmeta_s3_v1 (0xae2f50..0xae3974), hfr-fallback (0xae3d00..0xae3e10), and ddxbase (0xae3f40..).

All targets verified against unpacked A7S III 5.01 cpapp-b.bin.
"""
import argparse
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

CP_BASE = 0x108000
CP_SHA256 = "63122fceaeed8934258dba414bb215e4fc48631860eb6537e1b0c84cbe5d6843"
DRV_GLOBAL = 0x012A4BA8

D_PRE_GUARD_VA = 0x00AE3990
D_CODE_VA = 0x00AE39A0
X_PRE_GUARD_VA = 0x00AE3B40
X_CODE_VA = 0x00AE3B50
CAVE_LIMIT = 0x00AE3CF0  # strictly inside executable .text dead-zero tail (> 0xae3974 brawmeta_s3_v1, < 0xae3d00 hfr-fallback, < 0xae3f30 ddxbase, < 0xae4000 .rodata)

REPO = Path(__file__).resolve().parents[4]
DESIGNS_DIR = REPO / "windows/tools/modding/designs"
HELPER_DIR = REPO / "windows/tools/camera_tests/CT6_memory_read_check/helper"
MD = Cs(CS_ARCH_ARM, CS_MODE_THUMB)


def default_cpapp() -> Path:
    env = os.environ.get("S3_CPAPP") or os.environ.get("A7S3_CPAPP_B")
    if env:
        return Path(env)
    return REPO / "windows/work/extracted/a7s3_501/0700_part_image/dev/nflasha8_unpacked/cpapp-b.bin"


def find_zig_cc():
    r = subprocess.run([sys.executable, "-c", "import ziglang"], capture_output=True)
    if r.returncode == 0:
        return [sys.executable, "-m", "ziglang", "cc"]
    pz = Path(sys.executable).resolve().parent / "python-zig"
    if pz.is_file():
        return [str(pz), "cc"]
    for name in ("python-zig", "zig"):
        exe = shutil.which(name)
        if exe:
            return [exe, "cc"]
    raise RuntimeError("No zig / python-zig compiler found")


def read_cp(cp: bytes, va: int, n: int) -> bytes:
    off = va - CP_BASE
    assert 0 <= off and off + n <= len(cp), f"VA {va:#x} out of bounds"
    return cp[off : off + n]


def hx(b: bytes) -> str:
    return ", ".join(f"0x{x:02x}" for x in b)


def encode_bl(from_va: int, to_va: int) -> bytes:
    pc = from_va + 4
    off = (to_va & ~1) - (pc & ~1)
    assert -(1 << 24) <= off < (1 << 24) and (off & 1) == 0, f"BL out of range: {from_va:#x} -> {to_va:#x}"
    s = (off >> 24) & 1
    i1 = (off >> 23) & 1
    i2 = (off >> 22) & 1
    j1 = (~(i1 ^ s)) & 1
    j2 = (~(i2 ^ s)) & 1
    imm10 = (off >> 12) & 0x3FF
    imm11 = (off >> 1) & 0x7FF
    hw1 = 0xF000 | (s << 10) | imm10
    hw2 = 0xD000 | (j1 << 13) | (j2 << 11) | imm11
    return struct.pack("<HH", hw1, hw2)


def assemble_thumb2(zig_cc, asm_src: str, base_va: int, syms_in: dict) -> tuple:
    with tempfile.TemporaryDirectory() as td:
        td_p = Path(td)
        s_path = td_p / "cave.S"
        ld_path = td_p / "cave.ld"
        elf_path = td_p / "cave.elf"
        s_path.write_text(asm_src, encoding="ascii")
        ld_lines = [f"{k} = {v:#x};" for k, v in syms_in.items()]
        ld_lines.append(f"SECTIONS {{ . = {base_va:#x}; .text : {{ *(.text*) }} }}")
        ld_path.write_text("\n".join(ld_lines) + "\n", encoding="ascii")
        subprocess.run(
            zig_cc
            + [
                "-target",
                "arm-linux-gnueabihf",
                "-mthumb",
                "-mcpu=cortex_a9",
                "-mfpu=vfpv3-d16",
                "-nostdlib",
                f"-Wl,-T,{ld_path}",
                "-Wl,-e,0",
                str(s_path),
                "-o",
                str(elf_path),
            ],
            check=True,
        )
        elf = elf_path.read_bytes()

    e_shoff = struct.unpack_from("<I", elf, 32)[0]
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", elf, 46)
    shdrs = [struct.unpack_from("<10I", elf, e_shoff + i * e_shentsize) for i in range(e_shnum)]
    shstr_off = shdrs[e_shstrndx][4]
    get_name = lambda toff, idx: elf[toff + idx : elf.find(b"\x00", toff + idx)].decode("ascii", "ignore")

    text_bytes = symtab = strtab_off = None
    for sh in shdrs:
        name = get_name(shstr_off, sh[0])
        if name == ".text":
            assert sh[3] == base_va
            text_bytes = elf[sh[4] : sh[4] + sh[5]]
        elif sh[1] == 2:
            symtab = sh
        elif name == ".strtab":
            strtab_off = sh[4]
    assert text_bytes is not None and symtab is not None and strtab_off is not None
    syms = {}
    for off in range(0, symtab[5], symtab[9]):
        st_name, st_value = struct.unpack_from("<II", elf, symtab[4] + off)
        if st_name:
            syms[get_name(strtab_off, st_name)] = st_value
    while len(text_bytes) % 4 != 0:
        text_bytes += b"\x00"
    covered = sum(i.size for i in MD.disasm(text_bytes, base_va))
    assert covered == len(text_bytes), f"disasm {covered}/{len(text_bytes)}"
    return text_bytes, syms


def build_desqueeze_af_s3(cp: bytes, zig_cc) -> tuple:
    assert all(b == 0 for b in read_cp(cp, D_PRE_GUARD_VA, X_PRE_GUARD_VA - D_PRE_GUARD_VA)), "D_CODE_VA cave not zero"
    assert [struct.unpack_from("<I", read_cp(cp, 0xB4F460 + 4 * i, 4))[0] for i in range(8)] == [2, 1, 0, 3, 0, 3, 0, 4]
    assert struct.unpack("<d", read_cp(cp, 0x128628, 8))[0] == 480.0
    assert struct.unpack("<d", read_cp(cp, 0x128630, 8))[0] == 640.0
    assert struct.unpack("<d", read_cp(cp, 0x129A18, 8))[0] == 480.0
    assert struct.unpack("<d", read_cp(cp, 0x129A20, 8))[0] == 640.0

    asm = r"""
.syntax unified
.thumb
.fpu vfpv3-d16
.text

/* 0x12853c (cpActAfWindow): r0 = panel_idx, r1 = aspect_enum - 1 (0x12853a already decremented),
   lr = 0x128541, exit = lr + 0xd6 = 0x128617 (0x128616 | 1, r0 = result) */
.global d_hook_af
.thumb_func
d_hook_af:
    push {r4, r5, r6, lr}
    add lr, lr, #0xd6
    str lr, [sp, #12]
    mov r6, r0
    movw r2, #0xd744
    movt r2, #0xd4
    movw r3, #480
    vmov s14, r3
    vcvt.f64.s32 d7, s14
    vdiv.f64 d7, d7, d8
    vmul.f64 d4, d7, d9
    vmul.f64 d5, d1, d0
    vmul.f64 d6, d7, d10
    vmov.f64 d0, d2
    vmov.f64 d2, d6
    vmov.f64 d1, d5
    vmov.f64 d3, d4
    bl d_check_common_m1
    pop {r4, r5, r6, pc}

/* 0x129934 (cpActTrackingFrame): r0 = aspect_enum (1-based), r5 = panel_idx,
   d8 = src_h, d9 = y1, d10 = h, d11 = x_640, d13 = w / src_w, d14 = 640.0,
   lr = 0x129939, exit = lr + 0xd2 = 0x129a0b (0x129a0a | 1, r0 = result) */
.global d_hook_trk
.thumb_func
d_hook_trk:
    push {r4, r5, r6, lr}
    add lr, lr, #0xd2
    str lr, [sp, #12]
    mov r6, r5
    subs r1, r0, #1
    mov r0, r6
    movw r2, #0xd834
    movt r2, #0xd4
    movw r3, #480
    vmov s14, r3
    vcvt.f64.s32 d7, s14
    vdiv.f64 d7, d7, d8
    vmul.f64 d4, d7, d10
    vmul.f64 d5, d13, d14
    vmul.f64 d6, d7, d9
    vmov.f64 d0, d11
    vmov.f64 d2, d6
    vmov.f64 d1, d5
    vmov.f64 d3, d4
    bl d_check_common_m1
    pop {r4, r5, r6, pc}

d_check_common_m1:
    push {lr}
    cmp r1, #7
    bhi 1f
    movw r3, #0xf460
    movt r3, #0xb4
    ldr r1, [r3, r1, lsl #2]
    b 2f
1:
    movs r1, #0
2:
    add.w r0, r0, r0, lsl #2
    add.w r0, r2, r0, lsl #3
    add.w r0, r0, r1, lsl #3

    vcvtr.s32.f64 s0, d0
    vcvtr.s32.f64 s2, d2
    vcvtr.s32.f64 s4, d1
    vcvtr.s32.f64 s6, d3
    vmov r1, s0
    vmov r2, s2
    vmov r3, s4
    vmov ip, s6

    cmp r6, #2
    beq s3_check_hdmi

    ldrsh r4, [r0, #0]
    subs r4, r1, r4
    adds r4, r4, #5
    cmp r4, #10
    bhi s3_check_2b

    ldrsh r4, [r0, #4]
    subs r4, r3, r4
    adds r4, r4, #5
    cmp r4, #10
    bhi s3_check_2b

    cmn r2, #5
    blt s3_fail
    cmp ip, #160
    blt s3_fail
    add r4, r2, ip
    movw r5, #485
    cmp r4, r5
    ble s3_ok
    b s3_fail

s3_check_hdmi:
    cmn r1, #5
    blt s3_fail
    cmn r2, #5
    blt s3_fail
    cmp r3, #160
    blt s3_fail
    cmp ip, #160
    blt s3_fail
    add r4, r1, r3
    movw r5, #645
    cmp r4, r5
    bgt s3_fail
    add r4, r2, ip
    movw r5, #485
    cmp r4, r5
    ble s3_ok
    b s3_fail

s3_check_2b:
    subs r4, r1, #60
    cmp r4, #60
    bhi s3_fail
    movw r5, #430
    subs r4, r3, r5
    cmp r4, #70
    bhi s3_fail
    add r4, r3, r1, lsl #1
    subw r4, r4, #632
    cmp r4, #16
    bhi s3_fail
    cmp r2, #100
    blt s3_fail
    cmp ip, #200
    blt s3_fail
    add r4, r2, ip
    movw r5, #380
    cmp r4, r5
    bgt s3_fail

s3_ok:
    movs r0, #1
    pop {pc}
s3_fail:
    movs r0, #0
    pop {pc}
.balign 4
"""
    cave_code, syms = assemble_thumb2(zig_cc, asm, D_CODE_VA, {})
    assert len(cave_code) % 4 == 0 and D_CODE_VA + len(cave_code) + 16 <= X_PRE_GUARD_VA

    hook_specs = [
        ("d44-af-hook", 0x12853C, bytes.fromhex("b0ee423b"), "d_hook_af", "cpActAfWindow de-squeeze + HDMI r0==2 rect gate"),
        ("d44-trk-hook", 0x129934, bytes.fromhex("01380728"), "d_hook_trk", "cpActTrackingFrame de-squeeze + HDMI r0==2 rect gate"),
    ]
    guard_specs = [
        (D_PRE_GUARD_VA, 16, "zero padding before D cave"),
        (D_CODE_VA + len(cave_code), 16, "zero padding after D cave"),
        (0x12852C, 16, "cpActAfWindow instructions before 0x12853c"),
        (0x128540, 16, "cpActAfWindow instructions after 0x12853c"),
        (0x129924, 16, "cpActTrackingFrame instructions before 0x129934"),
        (0x129938, 16, "cpActTrackingFrame instructions after 0x129934"),
    ]

    words = [(D_CODE_VA + off, b"\x00" * 4, cave_code[off : off + 4]) for off in range(0, len(cave_code), 4)]
    for _pid, va, expected_old, sym, _note in hook_specs:
        assert va % 4 == 0
        actual = read_cp(cp, va, 4)
        assert actual == expected_old, f"site {va:#x}: got {actual.hex()}, expected {expected_old.hex()}"
        words.append((va, actual, encode_bl(va, syms[sym])))

    guards = [{"ram_address": hex(va), "bytes": read_cp(cp, va, ln).hex(), "note": note} for va, ln, note in guard_specs]
    sites = [
        {"ram_address": hex(va), "old": old.hex(), "new": new.hex(), "note": f"desqueeze_af_s3_v1 @ {va:#x}"}
        for va, old, new in words
    ]

    design = {
        "schema_version": 1,
        "design": "desqueeze_af_s3_v1",
        "build": "a7s3_501",
        "kind": "ram_words",
        "camera": "A7S III, firmware 5.01",
        "title": "De-Squeeze + HDMI 3:2 AF/Tracking box validation fix (volatile cpapp RAM)",
        "status": "OFFLINE-EMULATED ONLY — NOT YET RUN ON PHYSICAL HARDWARE",
        "target_binary": "cpapp-b.bin",
        "artifact_sha256": CP_SHA256,
        "generated_by": "windows/tools/modding/s3/gen_s3_desqueeze_osd.py",
        "persistent_writes": False,
        "ordered": True,
        "cave_range": [hex(D_CODE_VA), hex(D_CODE_VA + len(cave_code))],
        "summary": {"sites": len(sites), "bytes": len(sites) * 4, "guards": len(guards)},
        "sites": sites,
        "guards": guards,
    }
    return design, syms


def build_anamorphic_17x_s3(cp: bytes, zig_cc) -> tuple:
    assert all(b == 0 for b in read_cp(cp, X_PRE_GUARD_VA, CAVE_LIMIT - X_PRE_GUARD_VA)), "X_CODE_VA cave not zero"
    assert read_cp(cp, 0x1E4F98, 4) == bytes.fromhex("4ff0090e")
    assert read_cp(cp, 0x1E4FE0, 4) == bytes.fromhex("2de00020")

    drv_lo = DRV_GLOBAL & 0xFFFF
    drv_hi = (DRV_GLOBAL >> 16) & 0xFFFF
    syms_in = {
        "ret_lcd_calc": 0x1E4EE6 + 1,
        "ret_lcd_none": 0x1E4EBA + 1,
        "ret_hdmi_calc": 0x1E5446 + 1,
        "ret_hdmi_none": 0x1E54A6 + 1,
    }
    asm = f"""
.syntax unified
.thumb
.fpu vfpv3-d16
.text

/* Hooked via BL from 0x1e4e74 (cmp r0, #3; bhi 0x1e4eba):
   S3 stock codes 1..4 are r0=0..3 (1.3x, 1.5x, 1.8x, 2.0x); adds r0=4 (code 5 = 1.7x).
   S3 0x1e4e50 uses sl (r10) = num, r5 = den, preserving sb = obj & r6 = aspect. */
.global x_hook_lcd
.thumb_func
x_hook_lcd:
    cmp r0, #4
    beq x_lcd_17x
    cmp r0, #3
    bhi 8f
    bx lr
8:
    add sp, #0
    b.w ret_lcd_none
x_lcd_17x:
    cmp r6, #2
    beq 1f
    cmp r6, #5
    beq 50f
    b.w ret_lcd_none
50:
    mov.w sl, #90
    movw r5, #289
    b.w ret_lcd_calc
1:
    bl x_is_lcd_3x2
    cbnz r0, 27f
    mov.w sl, #45
    movs r5, #136
    b.w ret_lcd_calc
27:
    mov.w sl, #20
    movs r5, #51
    b.w ret_lcd_calc

/* Hooked via BL from 0x1e5378 (mov r0, r6; blx r1):
   Handles code 5 (1.7x) cleanly, returns to 0x1e537c for stock codes 1..4 (incl. stock 1.8x).
   S3 0x1e5364 uses r5 = num, r4 = den, scan [r6]+0x490, aspect [r6]+0x450! */
.global x_hook_hdmi
.thumb_func
x_hook_hdmi:
    push {{lr}}
    mov r0, r6
    blx r1
    ldrb r2, [r0]
    cmp r2, #5
    beq x_hdmi_17x
    pop {{pc}}
x_hdmi_17x:
    add sp, #4
    ldr r0, [r6]
    ldr.w r1, [r0, #0x490]
    mov r0, r6
    blx r1
    cmp r0, #0x16
    beq 4f
    cmp r0, #7
    bhi 7f
    cmp r0, #1
    beq 2f
    cmp r0, #6
    bhs 4f
    cmp r0, #3
    blo 8f
7:
    ldr r0, [r6]
    ldr.w r1, [r0, #0x450]
    mov r0, r6
    blx r1
    cmp r0, #5
    beq 4f
    cmp r0, #2
    beq 2f
8:
    b.w ret_hdmi_none
2:
    bl x_is_hdmi_3x2
    cbnz r0, 27f
    movs r5, #45
    movs r4, #136
    b.w ret_hdmi_calc
27:
    movs r5, #20
    movs r4, #51
    b.w ret_hdmi_calc
4:
    movs r5, #90
    movw r4, #289
    b.w ret_hdmi_calc

/* x_is_lcd_3x2(): checks *(u8*)0x1e4f9a == 0x02 (lcdratio32_s3_v1), else drive mode 0x8c0/0x820 */
x_is_lcd_3x2:
    push {{lr}}
    movw r0, #0x4f9a
    movt r0, #0x001e
    ldrb r0, [r0]
    cmp r0, #2
    beq 9f
    bl is_drv_3x2
    pop {{pc}}
9:
    movs r0, #1
    pop {{pc}}

/* x_is_hdmi_3x2(): checks *(u8*)0x1e4fe2 != 0 (hdmi32_s3_v1), else drive mode 0x8c0/0x820 */
x_is_hdmi_3x2:
    push {{lr}}
    movw r0, #0x4fe2
    movt r0, #0x001e
    ldrb r0, [r0]
    cbnz r0, 9f
    bl is_drv_3x2
    pop {{pc}}
9:
    movs r0, #1
    pop {{pc}}

is_drv_3x2:
    movw r0, #{drv_lo:#x}
    movt r0, #{drv_hi:#x}
    ldrh r0, [r0]
    ubfx r0, r0, #0, #13
    cmp.w r0, #0x8c0
    it ne
    cmpne.w r0, #0x820
    ite eq
    moveq r0, #1
    movne r0, #0
    bx lr
.balign 4
"""
    cave_code, syms = assemble_thumb2(zig_cc, asm, X_CODE_VA, syms_in)
    assert len(cave_code) % 4 == 0 and X_CODE_VA + len(cave_code) + 16 <= CAVE_LIMIT

    hook_specs = [
        ("x47-lcd-hook", 0x1E4E74, bytes.fromhex("032820d8"), encode_bl(0x1E4E74, syms["x_hook_lcd"]),
         "desqueeze_ratio add 1.7x (code 5) alongside stock 1.3/1.5/1.8/2.0x"),
        ("x47-hdmi-hook", 0x1E5378, bytes.fromhex("30468847"), encode_bl(0x1E5378, syms["x_hook_hdmi"]),
         "hdmi_desqueeze_ratio add 1.7x (code 5) alongside stock 1.3/1.5/1.8/2.0x"),
        ("x47-set-dsq", 0x60BE74, bytes.fromhex("052938bf"), bytes.fromhex("062938bf"),
         "SetDeSqueeze expand cmp r1,#5 -> cmp r1,#6 to allow code 5 (1.7x)"),
    ]
    guard_specs = [
        (X_PRE_GUARD_VA, 16, "zero padding before X cave"),
        (X_CODE_VA + len(cave_code), 16, "zero padding after X cave"),
        (0x1E4E64, 16, "desqueeze_ratio vtable before 0x1e4e74"),
        (0x1E4E78, 16, "desqueeze_ratio TBB after 0x1e4e74"),
        (0x1E5368, 16, "hdmi_desqueeze_ratio prologue before 0x1e5378"),
        (0x1E537C, 16, "hdmi_desqueeze_ratio TBB after 0x1e5378"),
        (0x60BE64, 16, "SetDeSqueeze before 0x60be74"),
        (0x60BE78, 16, "SetDeSqueeze after 0x60be74"),
    ]

    words = [(X_CODE_VA + off, b"\x00" * 4, cave_code[off : off + 4]) for off in range(0, len(cave_code), 4)]
    for _pid, va, expected_old, new_b, _note in hook_specs:
        assert va % 4 == 0
        actual = read_cp(cp, va, 4)
        assert actual == expected_old, f"site {va:#x}: got {actual.hex()}, expected {expected_old.hex()}"
        words.append((va, actual, new_b))

    guards = [{"ram_address": hex(va), "bytes": read_cp(cp, va, ln).hex(), "note": note} for va, ln, note in guard_specs]
    sites = [
        {"ram_address": hex(va), "old": old.hex(), "new": new.hex(), "note": f"anamorphic_17x_s3_v1 @ {va:#x}"}
        for va, old, new in words
    ]

    design = {
        "schema_version": 1,
        "design": "anamorphic_17x_s3_v1",
        "build": "a7s3_501",
        "kind": "ram_words",
        "camera": "A7S III, firmware 5.01",
        "title": "Anamorphic 1.7x (code 5) ratio alongside stock 1.3x/1.5x/1.8x/2.0x (volatile cpapp RAM)",
        "status": "OFFLINE-EMULATED ONLY — NOT YET RUN ON PHYSICAL HARDWARE",
        "target_binary": "cpapp-b.bin",
        "artifact_sha256": CP_SHA256,
        "generated_by": "windows/tools/modding/s3/gen_s3_desqueeze_osd.py",
        "persistent_writes": False,
        "ordered": True,
        "cave_range": [hex(X_CODE_VA), hex(X_CODE_VA + len(cave_code))],
        "summary": {"sites": len(sites), "bytes": len(sites) * 4, "guards": len(guards)},
        "sites": sites,
        "guards": guards,
    }
    return design, syms


def write_expected_header(design: dict, out_path: Path):
    name = design["design"]
    lines = [
        f"/* Auto-generated by {design['generated_by']} for {name}. DO NOT EDIT. */",
        f"/* Status: {design['status']} */",
        "",
        f'#define WORDS_DESIGN "{name}"',
        "#define WORDS_ORDERED 1",
        "",
        "struct ram_word { u32 address; u8 stock[4]; u8 changed[4]; };",
        "struct ram_guard { u32 address; u32 len; u8 bytes[16]; };",
        "",
        "static const struct ram_word ram_words[] = {",
    ]
    for s in design["sites"]:
        a = int(s["ram_address"], 16)
        old_b, new_b = bytes.fromhex(s["old"]), bytes.fromhex(s["new"])
        assert a % 4 == 0 and len(old_b) == 4 and len(new_b) == 4
        lines.append(f"    {{ 0x{a:08x}U, {{ {hx(old_b)} }}, {{ {hx(new_b)} }} }}, /* {s['note']} */")
    lines += ["};", "", "static const struct ram_guard ram_guards[] = {"]
    for g in design["guards"]:
        a = int(g["ram_address"], 16)
        gb = bytes.fromhex(g["bytes"])
        assert len(gb) <= 16
        pad = gb + b"\x00" * (16 - len(gb))
        lines.append(f"    {{ 0x{a:08x}U, {len(gb)}U, {{ {hx(pad)} }} }}, /* {g['note']} */")
    lines += ["};", ""]
    out_path.write_text("\n".join(lines), encoding="utf8")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cpapp", type=Path, default=default_cpapp())
    a = ap.parse_args()
    cp = a.cpapp.read_bytes()
    assert hashlib.sha256(cp).hexdigest() == CP_SHA256
    zig_cc = find_zig_cc()

    DESIGNS_DIR.mkdir(parents=True, exist_ok=True)
    d_design, _ = build_desqueeze_af_s3(cp, zig_cc)
    x_design, _ = build_anamorphic_17x_s3(cp, zig_cc)
    for design in (d_design, x_design):
        out_json = DESIGNS_DIR / f"{design['design']}.json"
        out_h = HELPER_DIR / f"expected_words_{design['design']}.h"
        out_json.write_text(json.dumps(design, indent=1) + "\n", encoding="utf8")
        write_expected_header(design, out_h)
        print(f"Wrote {out_json} ({design['summary']['sites']} sites, {design['summary']['guards']} guards) and {out_h}")


if __name__ == "__main__":
    main()
