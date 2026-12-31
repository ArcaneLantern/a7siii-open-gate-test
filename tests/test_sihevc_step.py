import json
import re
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

DESIGN = ROOT / "windows/tools/modding/designs/ogfilesih2560_s3_v1.json"
HEADER = CT6 / "helper/expected_mp_ogfilesih2560_s3_v1.h"
LOAD0 = 0x2EAFA4
AVCAM_PHYS = 0x401000000


def parse_mp_header(path: Path):
    txt = path.read_text(encoding="utf8")
    first = int(re.search(r"#define\s+MP_AV_FIRST\s+0x([0-9a-fA-F]+)UL", txt).group(1), 16)
    span = int(re.search(r"#define\s+MP_AV_BYTES\s+0x([0-9a-fA-F]+)UL", txt).group(1), 16)
    tables = {}
    for name in ("mp_av", "mp_lm"):
        m = re.search(rf"static const struct mp_site {name}\[\]\s*=\s*\{{(.*?)\}};", txt, re.S)
        rows = []
        for off_s, ln_s, kd_s, st_s, ch_s in re.findall(
            r"\{\s*0x([0-9a-fA-F]+),\s*(\d+),\s*(\d+),\s*\{\s*([^}]+)\},\s*\{\s*([^}]+)\}\s*\}", m.group(1)
        ):
            ln = int(ln_s)
            st = bytes(int(x.strip(), 16) for x in st_s.split(","))[:ln]
            ch = bytes(int(x.strip(), 16) for x in ch_s.split(","))[:ln]
            rows.append((int(off_s, 16), ln, int(kd_s), st, ch))
        tables[name] = rows
    return first, span, tables


def emu_mp_so(so_path: Path, lm_mem: bytes, av_mem: bytes, fail_lm_write=None, av_read_override=None, split_vma=False):
    from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_INTR
    from unicorn import arm64_const as A

    X = lambda n: getattr(A, f"UC_ARM64_REG_X{n}")
    elf = so_path.read_bytes()
    assert elf[:4] == b"\x7fELF" and struct.unpack_from("<H", elf, 0x12)[0] == 183 and len(elf) <= 65520
    off, es, num = struct.unpack_from("<Q", elf, 0x20)[0], *struct.unpack_from("<HH", elf, 0x36)
    ph = [struct.unpack_from("<IIQQQQQQ", elf, off + k * es) for k in range(num)]
    SO, LIB, AVVA, STACK, STOP = 0x10000000, 0x7F00000000, 0x60000000, 0x40000000, 0x50000000
    lib_map_sz = (LOAD0 + 0xFFF) & ~0xFFF
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    mu.reg_write(A.UC_ARM64_REG_CPACR_EL1, mu.reg_read(A.UC_ARM64_REG_CPACR_EL1) | (3 << 20))
    for base, size in ((SO, 0x100000), (LIB, lib_map_sz), (AVVA, 0x100000), (STACK, 0x100000), (STOP, 0x1000)):
        mu.mem_map(base, size)
    for p in ph:
        if p[0] == 1:
            mu.mem_write(SO + p[3], elf[p[2]:p[2] + p[5]])
    mu.mem_write(LIB, lm_mem[:LOAD0].ljust(lib_map_sz, b"\0"))
    av_buf = bytearray(av_mem)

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

    st = {"out": bytearray(), "lm_writes": [], "files": {}, "next": 10, "av": None, "pread_hits": 0}
    if split_vma:
        maps = (
            f"7f00000000-{LIB + 0x1000:x} r--p 00000000 fd:00 42 /usr/lib/libmpr.so\n"
            f"{LIB + 0x1000:x}-{LIB + lib_map_sz:x} r-xp 00001000 fd:00 42 /usr/lib/libmpr.so\n"
        ).encode()
    else:
        maps = f"7f00000000-{LIB + lib_map_sz:x} r-xp 00000000 fd:00 42 /usr/lib/libmpr.so\n".encode()

    def cstr(va):
        out = bytearray()
        while (ch := mu.mem_read(va + len(out), 1)[0]):
            out.append(ch)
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
            st["out"] += uc.mem_read(a[1], a[2])
            ret = a[2]
        elif nr == 67:
            o = a[3] - AVCAM_PHYS
            if st["av"] is not None:
                mo, mn = st["av"]
                av_buf[mo:mo + mn] = bytes(uc.mem_read(AVVA, mn))
            data = bytes(av_buf[o:o + a[2]])
            if av_read_override is not None and o == av_read_override[0]:
                st["pread_hits"] += 1
                if st["pread_hits"] == av_read_override[1]:
                    data = bytes(b ^ 0xFF for b in data)
            uc.mem_write(a[1], data)
            ret = a[2]
        elif nr == 68:
            st["lm_writes"].append(a[3] - LIB)
            if len(st["lm_writes"]) == fail_lm_write:
                ret = -5
            else:
                uc.mem_write(a[3], bytes(uc.mem_read(a[1], a[2])))
                ret = a[2]
        elif nr == 222:
            mo = a[5] - AVCAM_PHYS
            st["av"] = (mo, a[1])
            uc.mem_write(AVVA, bytes(av_buf[mo:mo + a[1]]))
            ret = AVVA
        elif nr == 215:
            mo, mn = st["av"]
            av_buf[mo:mo + mn] = bytes(uc.mem_read(AVVA, mn))
            st["av"] = None
        elif nr in (61, 175):
            ret = 0
        else:
            raise AssertionError(f"unhandled syscall {nr}")
        uc.reg_write(X(0), ret & 0xFFFFFFFFFFFFFFFF)

    mu.hook_add(UC_HOOK_INTR, svc)
    mu.reg_write(A.UC_ARM64_REG_SP, STACK + 0xF0000)
    mu.reg_write(A.UC_ARM64_REG_LR, STOP)
    mu.emu_start(ctor, STOP, count=100_000_000)
    assert mu.reg_read(A.UC_ARM64_REG_PC) == STOP and not st["files"] and st["av"] is None
    lm_after = bytes(mu.mem_read(LIB, LOAD0))
    return st["out"].decode(), lm_after, bytes(av_buf), st["lm_writes"]


class S3SiHevcStep(unittest.TestCase):
    def test_libraries_are_present_and_pinned(self):
        for step in ("Q19", "Q20"):
            name, sha, _ = s3_run.WRITE_STEPS[step]
            self.assertEqual(c.sha256((s3_run.S3 / name).read_bytes()), sha, step)
            self.assertIn(step, s3_run.LEVELS)

    def test_forms_and_cli_plans(self):
        self.assertEqual(s3_apply.STEPS["sihevc"], ("Q19",))
        self.assertEqual(s3_apply.STEPS["sihevc-putback"], ("Q20",))
        self.assertEqual(s3_apply.plan_for(s3_apply.STEPS["sihevc"], True), ("check", "Q19"))
        self.assertEqual(s3_apply.plan_for(s3_apply.STEPS["sihevc-putback"], False), ("Q20",))
        r = subprocess.run([sys.executable, "-I", "-B", str(CT6 / "s3_apply.py"), "apply", "--sihevc", "--dry-run"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn("libJit_s3_Q19.so", r.stdout)
        r_bad = subprocess.run([sys.executable, "-I", "-B", str(CT6 / "s3_apply.py"), "apply4224", "--sihevc", "--dry-run"],
                               capture_output=True, text=True)
        self.assertNotEqual(r_bad.returncode, 0)

    def test_design_is_data_only_and_disjoint_from_ogfile2560(self):
        d = json.loads(DESIGN.read_text(encoding="utf8"))
        self.assertEqual(len(d["patches"]), 44)
        self.assertTrue(all(not p.get("code") for p in d["patches"]))
        by_bin = {}
        for p in d["patches"]:
            by_bin.setdefault(p["binary"], []).append((int(p["file_off"], 16), len(p["old"]) // 2))
        designs_dir = ROOT / "windows/tools/modding/designs"
        for fname in ("ogfile2560_hs_s_s3_v1.json", "ogfile2560_hs_s_s3_v2.json"):
            for p in json.loads((designs_dir / fname).read_text(encoding="utf8")).get("patches", []):
                spans = by_bin.get(p.get("binary"), ())
                a, n = int(p["file_off"], 16), len(p["old"]) // 2
                self.assertFalse(any(a < s + m and s < a + n for s, m in spans), "%s overlaps %s at %#x" % (fname, p["binary"], a))

    def test_launchers_and_contrib_present(self):
        for name in ("sihevc_apply", "sihevc_putback"):
            self.assertTrue((ROOT / "macos" / (name + ".command")).is_file(), name)
            self.assertTrue((ROOT / "windows" / (name + ".cmd")).is_file(), name)
        base = ROOT / "contrib/a7siii/sihevc"
        for name in ("build_sihevc.py", "ogfilesih2560_s3_v1.json", "expected_mp_ogfilesih2560_s3_v1.h", "emulation_result_sihevc.txt", "README.md"):
            self.assertTrue((base / name).is_file(), name)

    def test_compiled_elf_unicorn_emulation(self):
        try:
            import unicorn  # noqa: F401
        except ImportError:
            self.skipTest("unicorn not installed")
        first, span, tables = parse_mp_header(HEADER)
        lm = bytearray(LOAD0)
        av = bytearray(first + span)
        for off, ln, _, st, _ in tables["mp_lm"]:
            lm[off:off + ln] = st
        for off, ln, _, st, _ in tables["mp_av"]:
            av[off:off + ln] = st
        lm_stock, av_stock = bytes(lm), bytes(av)
        lm_exp, av_exp = bytearray(lm_stock), bytearray(av_stock)
        for off, ln, kd, _, ch in tables["mp_lm"]:
            if kd == 1:
                lm_exp[off:off + ln] = ch
        for off, ln, kd, _, ch in tables["mp_av"]:
            if kd == 1:
                av_exp[off:off + ln] = ch
        lm_exp, av_exp = bytes(lm_exp), bytes(av_exp)

        q19 = s3_run.S3 / "libJit_s3_Q19.so"
        q20 = s3_run.S3 / "libJit_s3_Q20.so"

        rep, lm1, av1, w = emu_mp_so(q19, lm_stock, av_stock)
        self.assertIn("DONE: every site holds the target bytes (apply)", rep)
        self.assertEqual((lm1, av1, len(w)), (lm_exp, av_exp, 2))

        rep, lm2, av2, w = emu_mp_so(q19, lm1, av1)
        self.assertIn("NOTHING TO DO", rep)
        self.assertEqual((lm2, av2, len(w)), (lm1, av1, 0))

        rep, lm3, av3, w = emu_mp_so(q20, lm1, av1)
        self.assertIn("DONE: every site holds the target bytes (put back)", rep)
        self.assertEqual((lm3, av3, len(w)), (lm_stock, av_stock, 2))

        rep, lm4, av4, w = emu_mp_so(q20, lm3, av3)
        self.assertIn("NOTHING TO DO", rep)
        self.assertEqual((lm4, av4, len(w)), (lm_stock, av_stock, 0))

        for is_av, at in ((False, 0x04), (False, 0x2D44E8), (False, 0x2DC738), (True, 0x38BC2C), (True, 0x3918E8), (True, 0x3C2DF8 + 0x20)):
            blm, bav = bytearray(lm_stock), bytearray(av_stock)
            (bav if is_av else blm)[at] ^= 1
            rep, lma, ava, w = emu_mp_so(q19, bytes(blm), bytes(bav))
            self.assertIn("nothing is written", rep)
            self.assertEqual((lma, ava, len(w)), (bytes(blm), bytes(bav), 0))

        for so, blm, bav in ((q19, lm_stock, av_stock), (q20, lm_exp, av_exp)):
            for n in (1, 2):
                rep, lma, ava, _ = emu_mp_so(so, blm, bav, fail_lm_write=n)
                self.assertIn("NOT DONE: a step failed", rep)
                self.assertEqual((lma, ava), (blm, bav))
        rep, lma, ava, w = emu_mp_so(q19, lm_stock, av_stock, av_read_override=(0x391868, 2))
        self.assertIn("NOT DONE: a step failed", rep)
        self.assertEqual((lma, ava, len(w)), (lm_stock, av_stock, 0))

        # Split-VMA (r--p + r-xp) Linux 4.9 regression check
        rep, lm_s1, av_s1, w = emu_mp_so(q19, lm_stock, av_stock, split_vma=True)
        self.assertIn("DONE: every site holds the target bytes (apply)", rep)
        self.assertEqual((lm_s1, av_s1, len(w)), (lm_exp, av_exp, 2))
        rep, lm_s2, av_s2, w = emu_mp_so(q20, lm_s1, av_s1, split_vma=True)
        self.assertIn("DONE: every site holds the target bytes (put back)", rep)
        self.assertEqual((lm_s2, av_s2, len(w)), (lm_stock, av_stock, 2))


if __name__ == "__main__":
    unittest.main()
