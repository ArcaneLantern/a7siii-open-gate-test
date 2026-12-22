"""Offline Unicorn and lifecycle tests for battpct_s3_v1 (A7S III 5.01)."""
import hashlib
import json
import os
import struct
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CT6 = ROOT / "windows/tools/camera_tests/CT6_memory_read_check"
sys.path.insert(0, str(CT6))
import s3_apply  # noqa: E402
import ct1_common as c  # noqa: E402
import s3_run  # noqa: E402

DESIGN = ROOT / "windows/tools/modding/designs/battpct_s3_v1.json"
HEADER = CT6 / "helper/expected_pb_battpct_s3_v1.h"

CTN_USING = (
    0x1B6D25C,
    0x1B6D2D0,
    bytes.fromhex(
        "fd7bbda9fd030091f35301a9b3830091f40300aae00313aa8a2c4c94e23b359400004039c0010034"
        "59e034940000403960010035408c8052a3c30091a2a30091a1930091a02700b9e099805260cc1fb8"
        "a02b00b9e00314aa2f9aff97e00313aaaf2b4c9420008052f35341a9fd7bc3a8c0035fd6"
    ),
)
START_A = (
    0x20C75B8,
    0x20C7618,
    bytes.fromhex(
        "e0031baab8c3369410d31f941c0040397c010034e00313aab3c3369485771f941c004039a0bf40b9"
        "1c001c2ae00313aa9c0300529c1f0053e2c23694e0031baae0c23694dc000034428c8052e00314aa"
        "216a805211f6ff97cbffff17a0878052"
    ),
)
START_B = (
    0x20C7A78,
    0x20C7AD0,
    bytes.fromhex(
        "89c23694e1d11f941b0040391b010034e00313aa84c2369456761f941b004039e00313aa7b030052"
        "b6c13694baa30391e0031aaab3c13694db0000349f070071428c805221daff54416a805263feff17"
        "a0878052c331ec97"
    ),
)
PCT_USING = (
    0x23D8ED8,
    0x23D8F80,
    bytes.fromhex(
        "607841b9e0030035605841b975804639204800b9614a40b9826a40b9e003212a5f080071007c1f53"
        "00009f1a3f000071603201390100805280a2423960360139e0c79f1aa002002a80000035b57cd097"
        "1f000071e1179f1a802240b9613a01391f04007121020054817a41b93f000071410080520000811a"
        "603200b9130000141f0c0071a10000540000801215008052204800b9e0ffff17800240b995224139"
        "604a00b9dcffff17"
    ),
)
PCT_TOTAL = (
    0x23D93F4,
    0x23D944C,
    bytes.fromhex(
        "0000010b604a00b980008052603200b9802241396000003580c24239400000347f4200b9614a40b9"
        "000080523f0000710d010054802241398004003581c2423981000035707bd0971f000071e0179f1a"
        "603a013980f240b9"
    ),
)


def _emulate_caution_using(patched: bool) -> list:
    from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
    from unicorn.arm64_const import UC_ARM64_REG_SP, UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X30

    design = json.loads(DESIGN.read_text(encoding="utf8"))
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    for base, sz in ((0x1B53000, 0x1000), (0x1B6D000, 0x1000), (0x28A5000, 0x1000), (0x28BC000, 0x1000), (0x2E78000, 0x1000), (0x7000000, 0x10000)):
        mu.mem_map(base, sz)

    code = bytearray(CTN_USING[2])
    if patched:
        p = next(x for x in design["patches"] if x["id"] == "CTN-using")
        rel = int(p["file_off"], 16) - CTN_USING[0]
        code[rel:rel + 4] = bytes.fromhex(p["new"])
    mu.mem_write(CTN_USING[0], bytes(code))

    ret_insn = b"\xc0\x03\x5f\xd6"
    for addr in (0x1B53B70, 0x28A53E8, 0x28BC200, 0x2E7849C, 0x2E78178):
        mu.mem_write(addr, ret_insn)
    ng_ptr = 0x7001000
    acc_ptr = 0x7001010
    mu.mem_write(ng_ptr, b"\x01")
    mu.mem_write(acc_ptr, b"\x00")

    dialogs = []
    done = 0x7002000
    mu.mem_write(done, ret_insn)

    def on_code(uc, addr, _sz, _ud):
        if addr == 0x28BC200:
            uc.reg_write(UC_ARM64_REG_X0, ng_ptr)
        elif addr == 0x28A53E8:
            uc.reg_write(UC_ARM64_REG_X0, acc_ptr)
        elif addr == 0x1B53B70:
            x1 = uc.reg_read(UC_ARM64_REG_X1)
            dialogs.append(struct.unpack("<I", uc.mem_read(x1, 4))[0])
        elif addr == done:
            uc.emu_stop()

    mu.hook_add(UC_HOOK_CODE, on_code)
    mu.reg_write(UC_ARM64_REG_SP, 0x700E000)
    mu.reg_write(UC_ARM64_REG_X0, 0x7003000)
    mu.reg_write(UC_ARM64_REG_X30, done)
    mu.emu_start(CTN_USING[0], done + 4, count=200)
    return dialogs


def _emulate_startup_caution(which: str, patched: bool) -> bool:
    from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
    from unicorn.arm64_const import UC_ARM64_REG_SP, UC_ARM64_REG_W28, UC_ARM64_REG_X0, UC_ARM64_REG_X19, UC_ARM64_REG_X20, UC_ARM64_REG_X29

    design = json.loads(DESIGN.read_text(encoding="utf8"))
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    for base, sz in ((0x1BD4000, 0x1000), (0x20C4000, 0x5000), (0x28A5000, 0x1000), (0x28BC000, 0x1000), (0x2E78000, 0x1000), (0x7000000, 0x10000)):
        mu.mem_map(base, sz)

    slice_info = START_A if which == "A" else START_B
    pid = "CTN-start-A" if which == "A" else "CTN-start-B"
    code = bytearray(slice_info[2])
    if patched:
        p = next(x for x in design["patches"] if x["id"] == pid)
        rel = int(p["file_off"], 16) - slice_info[0]
        code[rel:rel + 4] = bytes.fromhex(p["new"])
    mu.mem_write(slice_info[0], bytes(code))

    ret_insn = b"\xc0\x03\x5f\xd6"
    for addr in (0x2E7849C, 0x2E78178, 0x28BC200, 0x28A53E8, 0x1BD41D8, 0x20C4E50, 0x20C7450, 0x20C753C, 0x20C7600, 0x20C7614, 0x20C7AC8):
        mu.mem_write(addr, ret_insn)
    ng_ptr, acc_ptr = 0x7001000, 0x7001010
    mu.mem_write(ng_ptr, b"\x01")
    mu.mem_write(acc_ptr, b"\x00")

    triggered = [False]

    def on_code(uc, addr, _sz, _ud):
        if addr == 0x28BC200:
            uc.reg_write(UC_ARM64_REG_X0, ng_ptr)
        elif addr == 0x28A53E8:
            uc.reg_write(UC_ARM64_REG_X0, acc_ptr)
        elif addr == 0x1BD41D8:
            uc.reg_write(UC_ARM64_REG_X0, 0)
        elif addr in (0x20C4E50, 0x20C7600, 0x20C7450):
            triggered[0] = True
            uc.emu_stop()
        elif addr in (0x20C7AC8, 0x20C7614, 0x20C753C):
            uc.emu_stop()

    mu.hook_add(UC_HOOK_CODE, on_code)
    mu.reg_write(UC_ARM64_REG_SP, 0x700D000)
    mu.reg_write(UC_ARM64_REG_X29, 0x700D100)
    mu.mem_write(0x700D100 + 0xBC, struct.pack("<I", 0))
    mu.reg_write(UC_ARM64_REG_X19, 0x7004000)
    mu.reg_write(UC_ARM64_REG_X20, 0x7005000)
    mu.reg_write(UC_ARM64_REG_W28, 0 if which == "A" else 1)
    mu.emu_start(slice_info[0], slice_info[1], count=200)
    return triggered[0]


def _emulate_percentage_using(patched: bool) -> tuple:
    from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
    from unicorn.arm64_const import UC_ARM64_REG_SP, UC_ARM64_REG_W0, UC_ARM64_REG_X1, UC_ARM64_REG_X19, UC_ARM64_REG_X20, UC_ARM64_REG_X3

    design = json.loads(DESIGN.read_text(encoding="utf8"))
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    for base, sz in ((0x17F8000, 0x1000), (0x23D8000, 0x2000), (0x7000000, 0x10000)):
        mu.mem_map(base, sz)

    code = bytearray(PCT_USING[2])
    if patched:
        for pid in ("PCT-using-1", "PCT-using-2"):
            p = next(x for x in design["patches"] if x["id"] == pid)
            rel = int(p["file_off"], 16) - PCT_USING[0]
            code[rel:rel + 4] = bytes.fromhex(p["new"])
    mu.mem_write(PCT_USING[0], bytes(code))
    mu.mem_write(0x17F81F8, b"\xc0\x03\x5f\xd6")
    mu.mem_write(0x23D8FA0, b"\xc0\x03\x5f\xd6")

    out_obj = 0x7002000
    in_obj = 0x7003000
    mu.mem_write(in_obj + 0x178, struct.pack("<I", 0))
    mu.mem_write(in_obj + 0x158, struct.pack("<I", 75))
    mu.mem_write(in_obj + 0x1A0, b"\x01")
    mu.mem_write(in_obj + 0x68, struct.pack("<I", 2))
    mu.mem_write(in_obj + 0x20, struct.pack("<I", 1))

    def on_code(uc, addr, _sz, _ud):
        if addr == 0x17F81F8:
            uc.reg_write(UC_ARM64_REG_W0, 0)
        elif addr == 0x23D8FA0:
            uc.emu_stop()

    mu.hook_add(UC_HOOK_CODE, on_code)
    mu.reg_write(UC_ARM64_REG_SP, 0x700E000)
    mu.reg_write(UC_ARM64_REG_X19, out_obj)
    mu.reg_write(UC_ARM64_REG_X20, in_obj)
    mu.reg_write(UC_ARM64_REG_X1, out_obj)
    mu.reg_write(UC_ARM64_REG_X3, in_obj)
    mu.emu_start(PCT_USING[0], 0x23D8FA4, count=200)
    pct_val = struct.unpack("<i", mu.mem_read(out_obj + 0x48, 4))[0]
    show_pct = mu.mem_read(out_obj + 0x4E, 1)[0]
    return pct_val, show_pct


def _emulate_percentage_total(patched: bool) -> int:
    from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
    from unicorn.arm64_const import UC_ARM64_REG_SP, UC_ARM64_REG_W0, UC_ARM64_REG_W1, UC_ARM64_REG_X19, UC_ARM64_REG_X20

    design = json.loads(DESIGN.read_text(encoding="utf8"))
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    for base, sz in ((0x17F8000, 0x1000), (0x23D9000, 0x2000), (0x7000000, 0x10000)):
        mu.mem_map(base, sz)

    code = bytearray(PCT_TOTAL[2])
    if patched:
        for pid in ("PCT-tot-1", "PCT-tot-2", "PCT-tot-3", "PCT-tot-4"):
            p = next(x for x in design["patches"] if x["id"] == pid)
            rel = int(p["file_off"], 16) - PCT_TOTAL[0]
            code[rel:rel + 4] = bytes.fromhex(p["new"])
    mu.mem_write(PCT_TOTAL[0], bytes(code))
    mu.mem_write(0x17F81F8, b"\xc0\x03\x5f\xd6")
    mu.mem_write(0x23D94BC, b"\x00\x00\x80\x52\xe1\xff\xff\x17")  # mov w0, #0; b #0x23d9444

    out_obj = 0x7002000
    in_obj = 0x7003000
    mu.mem_write(in_obj + 0x0, struct.pack("<I", 75))
    mu.mem_write(in_obj + 0x68, struct.pack("<I", 0))
    mu.mem_write(in_obj + 0x48, b"\x01")
    mu.mem_write(in_obj + 0xB0, b"\x01")

    def on_code(uc, addr, _sz, _ud):
        if addr == 0x17F81F8:
            uc.reg_write(UC_ARM64_REG_W0, 0)
        elif addr == 0x23D9448:
            uc.emu_stop()

    mu.hook_add(UC_HOOK_CODE, on_code)
    mu.reg_write(UC_ARM64_REG_SP, 0x700E000)
    mu.reg_write(UC_ARM64_REG_W0, 50)
    mu.reg_write(UC_ARM64_REG_W1, 25)
    mu.reg_write(UC_ARM64_REG_X19, out_obj)
    mu.reg_write(UC_ARM64_REG_X20, in_obj)
    mu.emu_start(PCT_TOTAL[0], PCT_TOTAL[1], count=200)
    return mu.mem_read(out_obj + 0x4E, 1)[0]


def _emulate_pb_elf(so_path: Path, appfw_mem: bytearray, dirty_guard: bool = False, split_vma: bool = False) -> str:
    """Run libJit_s3_j36/j37/j38 constructor in AArch64 Unicorn with /proc/self/maps and /proc/self/mem."""
    from elftools.elf.elffile import ELFFile
    from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_INTR
    from unicorn.arm64_const import (
        UC_ARM64_REG_X0,
        UC_ARM64_REG_X1,
        UC_ARM64_REG_X2,
        UC_ARM64_REG_X3,
        UC_ARM64_REG_X8,
        UC_ARM64_REG_X30,
        UC_ARM64_REG_SP,
    )

    AP_BASE = 0x10000000
    AP_END = 0x15029000
    ELF_BASE = 0x20000000

    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    mu.mem_map(ELF_BASE, 0x20000)
    mu.mem_map(0x21000000, 0x10000)

    init_arr_sec = None
    with open(so_path, "rb") as f:
        elf = ELFFile(f)
        for seg in elf.iter_segments():
            if seg["p_type"] == "PT_LOAD":
                mu.mem_write(ELF_BASE + seg["p_vaddr"], seg.data())
        for sec in elf.iter_sections():
            if sec["sh_type"] == "SHT_RELA":
                for rel in sec.iter_relocations():
                    if rel["r_info_type"] == 1027:
                        mu.mem_write(ELF_BASE + rel["r_offset"], struct.pack("<Q", ELF_BASE + rel["r_addend"]))
        sec = elf.get_section_by_name(".init_array")
        if sec is not None:
            init_arr_sec = (sec["sh_addr"], sec["sh_size"])

    init_arr = []
    if init_arr_sec is not None:
        raw_ia = bytes(mu.mem_read(ELF_BASE + init_arr_sec[0], init_arr_sec[1]))
        for off in range(0, len(raw_ia), 8):
            val = struct.unpack_from("<Q", raw_ia, off)[0]
            if val:
                init_arr.append(val)

    if split_vma:
        maps_bytes = (
            f"{AP_BASE:x}-{AP_BASE + 0x1000:x} r--p 00000000 00:00 1 /usr/lib/appFw.so\n"
            f"{AP_BASE + 0x1000:x}-{AP_END:x} r-xp 00001000 00:00 1 /usr/lib/appFw.so\n"
        ).encode("ascii")
    else:
        maps_bytes = f"{AP_BASE:x}-{AP_END:x} r-xp 00000000 00:00 1 /usr/lib/appFw.so\n".encode("ascii")
    guard_mem = bytearray(appfw_mem)
    if dirty_guard:
        guard_mem[0x23D8EC8] ^= 0xFF

    fds = {}
    next_fd = [10]
    result_buf = bytearray()

    def on_intr(uc, _intno, _ud):
        nr = uc.reg_read(UC_ARM64_REG_X8)
        x0 = uc.reg_read(UC_ARM64_REG_X0)
        x1 = uc.reg_read(UC_ARM64_REG_X1)
        x2 = uc.reg_read(UC_ARM64_REG_X2)
        x3 = uc.reg_read(UC_ARM64_REG_X3)

        def read_cstr(addr):
            out = bytearray()
            while True:
                b = bytes(uc.mem_read(addr + len(out), 1))[0]
                if b == 0 or len(out) > 256:
                    break
                out.append(b)
            return out.decode("ascii", "replace")

        if nr == 56:  # openat
            p = read_cstr(x1)
            fd = next_fd[0]
            next_fd[0] += 1
            if p.endswith("/proc/self/maps"):
                fds[fd] = ("maps", 0)
            elif p.endswith("/proc/self/mem"):
                fds[fd] = ("mem", 0)
            elif "readcheck_result.txt" in p:
                fds[fd] = ("out", 0)
            else:
                fd = -2
            uc.reg_write(UC_ARM64_REG_X0, fd & 0xFFFFFFFFFFFFFFFF)
        elif nr == 63:  # read
            kind, pos = fds.get(x0, ("none", 0))
            if kind == "maps":
                chunk = maps_bytes[pos:pos + x2]
                uc.mem_write(x1, chunk)
                fds[x0] = ("maps", pos + len(chunk))
                uc.reg_write(UC_ARM64_REG_X0, len(chunk))
            else:
                uc.reg_write(UC_ARM64_REG_X0, 0)
        elif nr == 64:  # write
            kind, _ = fds.get(x0, ("none", 0))
            if kind == "out":
                result_buf.extend(bytes(uc.mem_read(x1, x2)))
            uc.reg_write(UC_ARM64_REG_X0, x2)
        elif nr == 67:  # pread64
            off = x3 - AP_BASE
            if 0 <= off and off + x2 <= len(guard_mem):
                uc.mem_write(x1, bytes(guard_mem[off:off + x2]))
                uc.reg_write(UC_ARM64_REG_X0, x2)
            else:
                uc.reg_write(UC_ARM64_REG_X0, (-14) & 0xFFFFFFFFFFFFFFFF)
        elif nr == 68:  # pwrite64
            off = x3 - AP_BASE
            if 0 <= off and off + x2 <= len(guard_mem):
                guard_mem[off:off + x2] = bytes(uc.mem_read(x1, x2))
                uc.reg_write(UC_ARM64_REG_X0, x2)
            else:
                uc.reg_write(UC_ARM64_REG_X0, (-14) & 0xFFFFFFFFFFFFFFFF)
        elif nr == 57:  # close
            fds.pop(x0, None)
            uc.reg_write(UC_ARM64_REG_X0, 0)
        elif nr == 175:  # geteuid
            uc.reg_write(UC_ARM64_REG_X0, 0)
        elif nr == 93:  # exit
            uc.emu_stop()
        else:
            uc.reg_write(UC_ARM64_REG_X0, (-38) & 0xFFFFFFFFFFFFFFFF)

    mu.hook_add(UC_HOOK_INTR, on_intr)
    mu.reg_write(UC_ARM64_REG_SP, 0x2100E000)
    sentinel = ELF_BASE + 0x1F000
    mu.mem_write(sentinel, b"\xd5\x03\x20\x1f")
    for fn in init_arr:
        mu.reg_write(UC_ARM64_REG_X0, 0)
        mu.reg_write(UC_ARM64_REG_X30, sentinel)
        mu.emu_start(fn, sentinel, count=500000)
    if not dirty_guard:
        appfw_mem[:] = guard_mem
    return result_buf.decode("utf8", "replace")


class BattPctS3Tests(unittest.TestCase):
    def test_libraries_are_present_and_pinned(self):
        for step in ("j36", "j37", "j38"):
            name, sha, _ = s3_run.WRITE_STEPS[step]
            self.assertEqual(c.sha256((s3_run.S3 / name).read_bytes()), sha, step)
        self.assertEqual(len(s3_run.LEVELS), len(set(s3_run.LEVELS.values())))

    def test_design_and_header_match(self):
        design = json.loads(DESIGN.read_text(encoding="utf8"))
        self.assertFalse(design["persistent_writes"])
        self.assertEqual(len(design["patches"]), 16)
        text = HEADER.read_text(encoding="utf8")
        self.assertIn('#define PB_DESIGN "battpct_s3_v1"', text)
        self.assertIn('#define PB_LIB "appFw.so"', text)
        for p in design["patches"]:
            self.assertIn(p["file_off"], text)

    def test_plan_launchers_and_kit_options(self):
        self.assertEqual(s3_apply.STEPS["battpct-check"], ("j36",))
        self.assertEqual(s3_apply.STEPS["battpct"], ("j36", "j37"))
        self.assertEqual(s3_apply.STEPS["battpct-putback"], ("j38",))
        self.assertEqual(s3_apply.plan_for(s3_apply.STEPS["battpct"], True), ("j36", "j37"))
        for name in ("battpct_apply", "battpct_putback"):
            self.assertTrue((ROOT / "macos" / (name + ".command")).is_file())
            self.assertTrue((ROOT / "windows" / (name + ".cmd")).is_file())
        d = json.loads((ROOT / "desktop/kit_options.json").read_text(encoding="utf8"))
        args = [tuple(a["args"]) for a in d["actions"]]
        self.assertIn(("battpct",), args)
        self.assertIn(("battpct-putback",), args)
        self.assertIn("--batt-pct", d["extra"])

    def test_unicorn_caution_using(self):
        self.assertEqual(_emulate_caution_using(patched=False), [0x462])
        self.assertEqual(_emulate_caution_using(patched=True), [])

    def test_unicorn_caution_startup_paths(self):
        self.assertTrue(_emulate_startup_caution("A", patched=False))
        self.assertFalse(_emulate_startup_caution("A", patched=True))
        self.assertTrue(_emulate_startup_caution("B", patched=False))
        self.assertFalse(_emulate_startup_caution("B", patched=True))

    def test_unicorn_percentage_using(self):
        self.assertEqual(_emulate_percentage_using(patched=False), (75, 0))
        self.assertEqual(_emulate_percentage_using(patched=True), (75, 1))

    def test_unicorn_percentage_total_amount(self):
        self.assertEqual(_emulate_percentage_total(patched=False), 0)
        self.assertEqual(_emulate_percentage_total(patched=True), 1)

    def test_unicorn_elf_lifecycle_and_guard_refusal(self):
        design = json.loads(DESIGN.read_text(encoding="utf8"))
        appfw_mem = bytearray(0x2500000)
        for g in design["guards"]:
            off = int(g["file_off"], 16)
            appfw_mem[off:off + g["length"]] = bytes.fromhex(g["bytes"])
        for p in design["patches"]:
            off = int(p["file_off"], 16)
            appfw_mem[off:off + p["length"]] = bytes.fromhex(p["old"])

        j36 = s3_run.S3 / "libJit_s3_j36.so"
        j37 = s3_run.S3 / "libJit_s3_j37.so"
        j38 = s3_run.S3 / "libJit_s3_j38.so"

        self.assertIn("verdict: READY", _emulate_pb_elf(j36, appfw_mem))
        self.assertIn("!! refused: a guard or a site is not as it must be", _emulate_pb_elf(j37, appfw_mem, dirty_guard=True))
        self.assertIn("DONE: every site holds the target bytes (apply)", _emulate_pb_elf(j37, appfw_mem))
        for p in design["patches"]:
            off = int(p["file_off"], 16)
            self.assertEqual(appfw_mem[off:off + p["length"]], bytes.fromhex(p["new"]))
        self.assertIn("NOTHING TO DO", _emulate_pb_elf(j37, appfw_mem))
        self.assertIn("DONE: every site holds the target bytes (put back)", _emulate_pb_elf(j38, appfw_mem))
        for p in design["patches"]:
            off = int(p["file_off"], 16)
            self.assertEqual(appfw_mem[off:off + p["length"]], bytes.fromhex(p["old"]))
        self.assertIn("NOTHING TO DO", _emulate_pb_elf(j38, appfw_mem))

        # Split-VMA (r--p + r-xp) Linux 4.9 regression check
        self.assertIn("verdict: READY", _emulate_pb_elf(j36, appfw_mem, split_vma=True))
        self.assertIn("DONE: every site holds the target bytes (apply)", _emulate_pb_elf(j37, appfw_mem, split_vma=True))
        self.assertIn("DONE: every site holds the target bytes (put back)", _emulate_pb_elf(j38, appfw_mem, split_vma=True))
        for p in design["patches"]:
            off = int(p["file_off"], 16)
            self.assertEqual(appfw_mem[off:off + p["length"]], bytes.fromhex(p["old"]))

    def test_optional_real_appfw_verification_and_emulation(self):
        env_path = os.environ.get("A7S3_APPFW")
        if not env_path or not Path(env_path).is_file():
            self.skipTest("A7S3_APPFW not set")
        appfw_bytes = Path(env_path).read_bytes()
        design = json.loads(DESIGN.read_text(encoding="utf8"))
        self.assertEqual(hashlib.sha256(appfw_bytes).hexdigest(), design["artifact_sha256"]["appFw.so"])
        mem = bytearray(appfw_bytes[:0x2500000])
        self.assertIn("DONE: every site holds the target bytes (apply)", _emulate_pb_elf(s3_run.S3 / "libJit_s3_j37.so", mem))
        for p in design["patches"]:
            off = int(p["file_off"], 16)
            self.assertEqual(mem[off:off + p["length"]], bytes.fromhex(p["new"]))

    def test_cli_selftest_and_dry_run(self):
        for flag in ("--selftest", "--dry-run"):
            for cmd in ("battpct-check", "battpct", "battpct-putback"):
                r = subprocess.run(
                    [sys.executable, str(CT6 / "s3_apply.py"), cmd, flag],
                    capture_output=True, text=True, encoding="utf8",
                )
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_combined_cli_plans(self):
        r1 = subprocess.run(
            [sys.executable, str(CT6 / "s3_apply.py"), "apply", "--batt-pct", "--selftest"],
            capture_output=True, text=True, encoding="utf8",
        )
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        self.assertIn("j36", r1.stdout)
        self.assertIn("j37", r1.stdout)
        r2 = subprocess.run(
            [sys.executable, str(CT6 / "s3_apply.py"), "putback", "--batt-pct", "--dry-run"],
            capture_output=True, text=True, encoding="utf8",
        )
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertIn("j38", r2.stdout)


if __name__ == "__main__":
    unittest.main()
