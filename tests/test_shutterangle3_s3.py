"""Offline checks and Unicorn emulation for shutterangle3_s3_v1 (A7S III 5.01).

OFFLINE-EMULATED ONLY — NOT YET RUN ON PHYSICAL HARDWARE.

Always runs (no firmware files required):
  - Design JSON, generated C header, SHA-256 library pins, ELF DT_NEEDED checks
  - s3_run / s3_apply / desktop/kit_options.json / launcher wiring and --selftest / --dry-run
  - Static check that fn_apply_shutter passes w3=0, w4=0 to ADDR_BUILD_VALID_LIST (0x02dbe534)
  - Full AArch64 Unicorn ELF emulation of compiled libJit_s3_u36.so, u37.so, u38.so:
    read-only check, apply (cave first, 14 hooks last), idempotency, putback (hooks first,
    cave last, bit-exact), guard/cave/hook refusals, and pwrite64 readback/undo rollbacks.

Runs additionally when A7S III 5.01 appFw.so is provided via S3_APPFW (or windows/work/extracted/...):
  - Full AArch64 Unicorn execution on real appFw.so (lock-free mode gate across 12 modes,
    unified set_shut_seq, PAL 25p / NTSC 23.98p 180° -> 1/50 with w3=w4=0 and zero phantom
    1/24/1/48/1/96, XAVC HS 4K/S/S-I/S&Q FPS sync, C1 toggle, dual-plane centered "180°" OSD,
    FooterTouch, RTOS hide, and real appFw.so u36/u37/u38 ELF verification).
"""
from __future__ import annotations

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
DES = ROOT / "windows/tools/modding/designs"
HLP = CT6 / "helper"
HS3 = CT6 / "helper_s3"
CONTRIB = ROOT / "contrib/a7siii/shutter3"
DESIGN = CONTRIB / "shutterangle3_s3_v1.json"

sys.path.insert(0, str(CT6))
sys.path.insert(0, str(CONTRIB))
import s3_apply  # noqa: E402 (adds CT1_usb_first_contact to sys.path)
import ct1_common as c  # noqa: E402
import s3_run  # noqa: E402

try:
    from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_INTR
    from unicorn import arm64_const as A
    import build_shutter3 as bs3
    HAS_UNICORN = True
except ImportError:
    HAS_UNICORN = False
    bs3 = None


def _find_s3_appfw() -> Path | None:
    if not HAS_UNICORN:
        return None
    for cand in (
        os.environ.get("S3_APPFW"),
        os.environ.get("A7S3_APPFW"),
        str(Path(os.environ["A7S3_FW_ROOT"]) / "nflasha15_unpacked/lib/appFw.so") if os.environ.get("A7S3_FW_ROOT") else None,
        str(ROOT / "windows/work/extracted/a7s3_501/0700_part_image/dev/nflasha15/lib/appFw.so"),
        str(ROOT / "windows/work/extracted/a7s3_501/0700_part_image/dev/nflasha15_unpacked/lib/appFw.so"),
    ):
        if cand and Path(cand).is_file():
            return Path(cand)
    return None


def _build_synthetic_appfw(design: dict) -> bytearray:
    import re
    mapped = 0x0502835F
    buf = bytearray(mapped)
    hdr = (HLP / "expected_pb_shutterangle3_s3_v1.h").read_text(encoding="ascii")
    for m in re.finditer(r"\{\s*(0x[0-9a-fA-F]+),\s*(\d+),\s*(\d+),\s*\{\s*([^}]+)\}", hdr):
        va, ln = int(m.group(1), 16), int(m.group(2))
        old_b = bytes(int(x.strip(), 16) for x in m.group(4).split(","))[:ln]
        buf[va:va + ln] = old_b
    for p in design["patches"]:
        va = int(p["va"], 16)
        old_b = bytes.fromhex(p["old"])
        buf[va:va + len(old_b)] = old_b
    return buf


def _elf_needed(so_path: Path) -> list[str]:
    elf = so_path.read_bytes()
    off, es, num = struct.unpack_from("<Q", elf, 0x20)[0], *struct.unpack_from("<HH", elf, 0x36)
    ph = [struct.unpack_from("<IIQQQQQQ", elf, off + k * es) for k in range(num)]
    va2off = lambda va: next(p[2] + va - p[3] for p in ph if p[0] == 1 and p[3] <= va < p[3] + p[5])
    dyn = next(p for p in ph if p[0] == 2)
    tags, needed = {}, []
    for o in range(dyn[2], dyn[2] + dyn[5], 16):
        t, v = struct.unpack_from("<qQ", elf, o)
        if t == 0:
            break
        needed.append(v) if t == 1 else tags.__setitem__(t, v)
    cstr = lambda o: elf[o:elf.index(b"\0", o)].decode()
    return [cstr(va2off(tags[5]) + n) for n in needed]


def _run_pb_so_synth(so_path: Path, app_mem: bytearray, fail_write: int | None = None, split_vma: bool = False):
    """Emulate a compiled libJit_s3_u*.so ELF in Unicorn ARM64 without needing the full appFw.so."""
    elf = so_path.read_bytes()
    assert elf[:4] == b"\x7fELF" and struct.unpack_from("<H", elf, 0x12)[0] == 183 and len(elf) <= 65520
    off, es, num = struct.unpack_from("<Q", elf, 0x20)[0], *struct.unpack_from("<HH", elf, 0x36)
    ph = [struct.unpack_from("<IIQQQQQQ", elf, off + k * es) for k in range(num)]
    SO, APP, STACK, STOP = 0x10000000, 0x7F00000000, 0x40000000, 0x50000000
    APPFW_MAPPED = len(app_mem)
    APP_MAP_SZ = (APPFW_MAPPED + 0xFFF) & ~0xFFF
    X = lambda n: getattr(A, f"UC_ARM64_REG_X{n}")

    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    mu.reg_write(A.UC_ARM64_REG_CPACR_EL1, mu.reg_read(A.UC_ARM64_REG_CPACR_EL1) | (3 << 20))
    for base, size in ((SO, 0x100000), (STACK, 0x100000), (STOP, 0x1000), (APP, APP_MAP_SZ)):
        mu.mem_map(base, size)
    mu.mem_write(APP, bytes(app_mem))
    for p in ph:
        if p[0] == 1:
            mu.mem_write(SO + p[3], elf[p[2]:p[2] + p[5]])
    dyn = next(p for p in ph if p[0] == 2)
    tags = {}
    for o in range(dyn[2], dyn[2] + dyn[5], 16):
        t, v = struct.unpack_from("<qQ", elf, o)
        if t == 0:
            break
        assert t != 1
        tags[t] = v
    va2off = lambda va: next(p[2] + va - p[3] for p in ph if p[0] == 1 and p[3] <= va < p[3] + p[5])
    for t, s in ((7, 8), (23, 2)):
        for o in range(va2off(tags[t]), va2off(tags[t]) + tags[s], 24) if t in tags else ():
            where, info, add = struct.unpack_from("<QQq", elf, o)
            assert info & 0xFFFFFFFF == 1027
            mu.mem_write(SO + where, struct.pack("<Q", SO + add))
    ctor = struct.unpack("<Q", mu.mem_read(SO + tags[25], 8))[0]

    st = {"out": bytearray(), "writes": [], "files": {}, "next": 10}
    if split_vma:
        maps = (
            f"{APP:x}-{APP + 0x1000:x} r--p 00000000 fd:00 42 /usr/lib/appFw.so\n"
            f"{APP + 0x1000:x}-{APP + APPFW_MAPPED:x} r-xp 00001000 fd:00 42 /usr/lib/appFw.so\n"
        ).encode()
    else:
        maps = f"{APP:x}-{APP + APPFW_MAPPED:x} r-xp 00000000 fd:00 42 /usr/lib/appFw.so\n".encode()

    def cstr(va):
        out = bytearray()
        while (b := mu.mem_read(va + len(out), 1)[0]):
            out.append(b)
        return out.decode()

    def svc(uc, *_):
        nr, a = uc.reg_read(X(8)), [uc.reg_read(X(i)) for i in range(6)]
        ret = 0
        if nr == 56:
            ret = st["next"]
            st["next"] += 1
            st["files"][ret] = [cstr(a[1]), 0]
        elif nr == 57:
            st["files"].pop(a[0])
        elif nr == 63:
            name, pos = st["files"][a[0]]
            chunk = maps[pos:pos + a[2]] if name == "/proc/self/maps" else b""
            if chunk:
                uc.mem_write(a[1], chunk)
            st["files"][a[0]][1] += len(chunk)
            ret = len(chunk)
        elif nr == 64:
            assert st["files"][a[0]][0].endswith("readcheck_result.txt")
            st["out"] += uc.mem_read(a[1], a[2])
            ret = a[2]
        elif nr == 67:
            assert st["files"][a[0]][0] == "/proc/self/mem" and APP <= a[3] and a[3] + a[2] <= APP + APPFW_MAPPED
            o = a[3] - APP
            uc.mem_write(a[1], bytes(app_mem[o:o + a[2]]))
            ret = a[2]
        elif nr == 68:
            assert st["files"][a[0]][0] == "/proc/self/mem" and APP <= a[3] and a[3] + a[2] <= APP + APPFW_MAPPED
            st["writes"].append(a[3] - APP)
            if fail_write is not None and len(st["writes"]) == fail_write:
                ret = -5
            else:
                data = bytes(uc.mem_read(a[1], a[2]))
                uc.mem_write(a[3], data)
                app_mem[a[3] - APP:a[3] - APP + a[2]] = data
                ret = a[2]
        elif nr in (61, 175):
            ret = 0
        else:
            raise AssertionError(f"unhandled syscall {nr}")
        uc.reg_write(X(0), ret & 0xFFFFFFFFFFFFFFFF)

    mu.hook_add(UC_HOOK_INTR, svc)
    mu.reg_write(A.UC_ARM64_REG_SP, STACK + 0xF0000)
    mu.reg_write(A.UC_ARM64_REG_LR, STOP)
    mu.emu_start(ctor, STOP, count=200_000_000)
    assert mu.reg_read(A.UC_ARM64_REG_PC) == STOP and not st["files"]
    return st["out"].decode(), st["writes"]


class ShutterAngle3S3Tests(unittest.TestCase):
    def test_libraries_present_pinned_and_freestanding(self):
        for step, expected_lv in (("u36", 4436), ("u37", 4437), ("u38", 4438)):
            self.assertEqual(s3_run.LEVELS[step], expected_lv)
            name, sha, _ = s3_run.WRITE_STEPS[step]
            p = HS3 / name
            raw = p.read_bytes()
            self.assertLessEqual(len(raw), 65520)
            self.assertEqual(c.sha256(raw), sha, step)
            self.assertEqual(struct.unpack_from("<H", raw, 0x12)[0], 183)
            self.assertEqual(_elf_needed(p), [])

    def test_forms_plan_options_and_launchers(self):
        self.assertEqual(s3_apply.STEPS["shutterangle3-check"], ("u36",))
        self.assertEqual(s3_apply.STEPS["shutterangle3"], ("u36", "u37"))
        self.assertEqual(s3_apply.STEPS["shutterangle3-putback"], ("u38",))
        self.assertEqual(s3_apply.plan_for(s3_apply.STEPS["shutterangle3"], True), ("u36", "u37"))
        self.assertEqual(s3_apply.plan_for(s3_apply.STEPS["shutterangle3-putback"], False), ("u38",))
        self.assertEqual(s3_apply.plan_for(s3_apply.STEPS["apply"], True)[0], "check")

        opts = json.loads((ROOT / "desktop/kit_options.json").read_text(encoding="utf8"))
        action_args = [tuple(a["args"]) for a in opts["actions"]]
        for args in (("shutterangle3-check",), ("shutterangle3",), ("shutterangle3-putback",)):
            self.assertIn(args, action_args)
        apply_action = next(a for a in opts["actions"] if a["args"] == ["shutterangle3"])
        self.assertIn("OFFLINE-EMULATED ONLY", apply_action["text"])
        self.assertIn("--shutterangle3", opts["extra"])

        for name in ("shutterangle3_apply", "shutterangle3_putback"):
            self.assertTrue((ROOT / "macos" / f"{name}.command").is_file(), name)
            self.assertTrue((ROOT / "windows" / f"{name}.cmd").is_file(), name)

        for fname in (
            "build_shutter3.py", "shutterangle3_s3_v1.json",
            "expected_pb_shutterangle3_s3_v1.h", "emulation_result_shutter3.txt", "README.md",
        ):
            self.assertTrue((CONTRIB / fname).is_file(), fname)
        self.assertEqual((CONTRIB / "shutterangle3_s3_v1.json").read_bytes(), (DES / "shutterangle3_s3_v1.json").read_bytes())
        self.assertEqual(
            (CONTRIB / "expected_pb_shutterangle3_s3_v1.h").read_bytes(),
            (HLP / "expected_pb_shutterangle3_s3_v1.h").read_bytes(),
        )

    def test_design_has_14_hooks_and_disjoint_from_other_appfw_designs(self):
        d = json.loads(DESIGN.read_text(encoding="utf8"))
        self.assertEqual(d["design"], "shutterangle3_s3_v1")
        self.assertEqual(d["rx_cave"]["base"], "0x1696000")
        self.assertEqual(d["rw_state"]["base"], "0x8ea0000")
        hooks = [p for p in d["patches"] if p.get("kind") == "S-hook"]
        self.assertEqual(len(hooks), 14)

        our_spans = [(int(p["va"], 16), len(p["old"]) // 2) for p in d["patches"]]
        for jpath in sorted(DES.glob("*_s3_*.json")):
            if jpath.name == "shutterangle3_s3_v1.json":
                continue
            other = json.loads(jpath.read_text(encoding="utf8"))
            for p in other.get("patches", []):
                if p.get("binary") != "appFw.so":
                    continue
                va = int(p["va"], 16)
                ln = len(p["old"]) // 2
                self.assertFalse(
                    any(va < oa + on and oa < va + ln for oa, on in our_spans),
                    f"overlap with {jpath.name} at {va:#x}",
                )

    def test_fn_apply_shutter_passes_zero_cinema_flags_to_build_valid_list(self):
        d = json.loads(DESIGN.read_text(encoding="utf8"))
        cave_base = int(d["rx_cave"]["base"], 16)
        cave = bytearray(int(d["rx_cave"]["padded_bytes"]))
        for p in d["patches"]:
            if p.get("kind") == "S-cave":
                off = int(p["va"], 16) - cave_base
                raw = bytes.fromhex(p["new"])
                cave[off:off + len(raw)] = raw

        fn_va = int(d["labels"]["fn_apply_shutter"], 16)
        end_va = int(d["labels"]["tramp_set_shut_seq"], 16)
        found_bl_build = False
        for va in range(fn_va, end_va, 4):
            w = struct.unpack_from("<I", cave, va - cave_base)[0]
            if (w & 0xFC000000) == 0x94000000:
                imm = w & 0x3FFFFFF
                if imm & 0x2000000:
                    imm -= 0x4000000
                tgt = va + imm * 4
                if tgt == 0x02DBE534:
                    found_bl_build = True
                    prev = [struct.unpack_from("<I", cave, va - cave_base - 4 * k)[0] for k in range(1, 8)]
                    self.assertIn(0x52800003, prev, "missing movz w3, #0 before ADDR_BUILD_VALID_LIST")
                    self.assertIn(0x52800004, prev, "missing movz w4, #0 before ADDR_BUILD_VALID_LIST")
        self.assertTrue(found_bl_build)

    def test_cli_selftest_and_dry_run(self):
        for args in (
            ["shutterangle3", "--selftest"],
            ["shutterangle3", "--dry-run"],
            ["shutterangle3-putback", "--selftest"],
            ["shutterangle3-check", "--dry-run"],
        ):
            r = subprocess.run(
                [sys.executable, "-I", "-B", str(CT6 / "s3_apply.py"), *args],
                cwd=str(ROOT), capture_output=True, text=True, check=True,
            )
            self.assertEqual(r.returncode, 0, args)

    @unittest.skipUnless(HAS_UNICORN, "unicorn not installed")
    def test_u36_u37_u38_elf_lifecycle_refusals_and_rollback(self):
        d = json.loads(DESIGN.read_text(encoding="utf8"))
        stock = _build_synthetic_appfw(d)
        u36, u37, u38 = (HS3 / f"libJit_s3_u{lv}.so" for lv in (36, 37, 38))
        write_offs = [int(p["va"], 16) for p in d["patches"]]

        mem = bytearray(stock)
        rep, w = _run_pb_so_synth(u36, mem)
        self.assertIn("verdict: READY:", rep)
        self.assertEqual(w, [])
        self.assertEqual(mem, stock)

        rep, w = _run_pb_so_synth(u37, mem)
        self.assertIn("DONE", rep)
        self.assertEqual(w, write_offs)
        applied_snap = bytearray(mem)

        rep, w = _run_pb_so_synth(u37, mem)
        self.assertIn("NOTHING TO DO", rep)
        self.assertEqual(w, [])
        self.assertEqual(mem, applied_snap)

        rep, w = _run_pb_so_synth(u38, mem)
        self.assertIn("DONE", rep)
        self.assertEqual(w, write_offs[::-1])
        self.assertEqual(mem, stock)

        rep, w = _run_pb_so_synth(u38, mem)
        self.assertIn("NOTHING TO DO", rep)
        self.assertEqual(w, [])

        for at in (0x04, 0x01696040, 0x023FC6E4, 0x018798CC):
            bad = bytearray(stock)
            bad[at] ^= 1
            snap = bytes(bad)
            rep, w = _run_pb_so_synth(u37, bad)
            self.assertIn("nothing is written", rep)
            self.assertEqual(w, [])
            self.assertEqual(bytes(bad), snap)

        n_tot = len(write_offs)
        for so, start_img in ((u37, stock), (u38, applied_snap)):
            for pos in (1, 10, n_tot - 14, n_tot - 13, n_tot):
                m = bytearray(start_img)
                rep, _ = _run_pb_so_synth(so, m, fail_write=pos)
                self.assertIn("NOT DONE", rep)
                self.assertEqual(m, start_img)

        # Split-VMA (r--p + r-xp) Linux 4.9 regression check
        m = bytearray(stock)
        rep, w = _run_pb_so_synth(u36, m, split_vma=True)
        self.assertIn("verdict: READY:", rep)
        self.assertEqual(w, [])
        rep, w = _run_pb_so_synth(u37, m, split_vma=True)
        self.assertIn("DONE", rep)
        self.assertEqual(w, write_offs)
        rep, w = _run_pb_so_synth(u38, m, split_vma=True)
        self.assertIn("DONE", rep)
        self.assertEqual(w, write_offs[::-1])
        self.assertEqual(m, stock)

    def test_real_appfw_emulation(self):
        app_path = _find_s3_appfw()
        if app_path is None:
            self.skipTest("A7S III 5.01 appFw.so not present (set S3_APPFW)")
        z = app_path.read_bytes()
        self.assertEqual(hashlib.sha256(z).hexdigest(), bs3.S3_SHA256)
        cave_new, labels, hook_specs, sites, _, _ = bs3.build_artifacts(z)
        log = []
        bs3.emu_logic(z, cave_new, labels, hook_specs, log)
        bs3.emu_libs(z, sites, log)
        self.assertEqual(len(log), 8)
        self.assertTrue(all(line.startswith("PASS ") for line in log))


if __name__ == "__main__":
    unittest.main()
