"""Offline tests and Unicorn emulation for desqueeze_af_s3_v1 & anamorphic_17x_s3_v1 (A7S III 5.01).

Status: OFFLINE-EMULATED ONLY — NOT YET RUN ON PHYSICAL HARDWARE.

Always runs (no firmware files required):
  - Design JSONs, generated C headers, SHA-256 library pins, ELF DT_NEEDED checks
  - Disjointness from stock/open-gate designs & hdmi32_pro_s3_v1 (0xae2f60..0xae3068)
  - s3_run / s3_apply / desktop/kit_options.json / launcher wiring and dry-run/selftest CLI
  - Full AArch64 Unicorn emulation of all 6 compiled .so binaries (d43..d48):
    read-only check, apply, idempotency, putback, guard refusal, and readback-failure rollbacks

Runs additionally when A7S III 5.01 cpapp-b.bin is provided via A7S3_CPAPP_B / S3_CPAPP (or windows/work/extracted/...):
  - Full ARM32 Thumb-2 + VFP Unicorn execution on real cpapp-b.bin patched by d44 + d47 ELFs:
    cpActAfWindow (0x12853c), cpActTrackingFrame (0x129934), SetDeSqueeze (0x60be74),
    desqueeze_ratio (0x1e4e50, stock codes 1..4 + new code 5 = 1.7x), and
    hdmi_desqueeze_ratio (0x1e5364, stock codes 1..4 + new code 5 = 1.7x incl. 3:2 & 17:9 paths).
"""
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
BASE = 0x108000
DRV_GLOBAL = 0x012A4BA8

sys.path.insert(0, str(CT6))
import s3_apply  # noqa: E402
import ct1_common as c  # noqa: E402
import s3_run  # noqa: E402

try:
    from unicorn import (
        Uc,
        UC_ARCH_ARM,
        UC_ARCH_ARM64,
        UC_ERR_FETCH_PROT,
        UC_ERR_WRITE_PROT,
        UC_HOOK_CODE,
        UC_HOOK_INTR,
        UC_MODE_ARM,
        UC_MODE_THUMB,
        UC_PROT_ALL,
        UC_PROT_READ,
        UC_PROT_WRITE,
        UcError,
    )
    from unicorn import arm64_const as A64
    from unicorn import arm_const as R32
    HAS_UNICORN = True
except ImportError:
    HAS_UNICORN = False

try:
    import Cryptodome  # noqa: F401
    HAS_CRYPTO = True
except ImportError:
    try:
        import Crypto  # noqa: F401
        HAS_CRYPTO = True
    except ImportError:
        HAS_CRYPTO = False


def _find_cpapp():
    candidates = []
    for var in ("A7S3_CPAPP_B", "S3_CPAPP"):
        if os.environ.get(var):
            candidates.append(Path(os.environ[var]))
    candidates.append(ROOT / "windows/work/extracted/a7s3_501/0700_part_image/dev/nflasha8/cpapp-b.bin")
    candidates.append(ROOT / "windows/work/extracted/a7s3_501/0700_part_image/dev/nflasha8_unpacked/cpapp-b.bin")
    for p in candidates:
        if p.is_file():
            return p
    return None


def _elf_needed(so_path):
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


def _load_elf_arm64(so_path):
    elf = so_path.read_bytes()
    off, es, num = struct.unpack_from("<Q", elf, 0x20)[0], *struct.unpack_from("<HH", elf, 0x36)
    ph = [struct.unpack_from("<IIQQQQQQ", elf, off + k * es) for k in range(num)]
    SOB, STUB, BUF, PHYS, STACK, STOP = 0x10000000, 0x20000000, 0x30000000, 0x410000000, 0x40000000, 0x50000000
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    mu.reg_write(A64.UC_ARM64_REG_CPACR_EL1, mu.reg_read(A64.UC_ARM64_REG_CPACR_EL1) | (3 << 20))
    for base, size in ((SOB, 0x100000), (STUB, 0x1000), (STACK, 0x100000), (STOP, 0x1000)):
        mu.mem_map(base, size)
    mu.mem_map(BUF, 0x2000, UC_PROT_READ)
    for p in ph:
        if p[0] == 1:
            mu.mem_write(SOB + p[3], elf[p[2]:p[2] + p[5]])
    va2off = lambda va: next(p[2] + va - p[3] for p in ph if p[0] == 1 and p[3] <= va < p[3] + p[5])
    dyn = next(p for p in ph if p[0] == 2)
    tags, needed = {}, []
    for o in range(dyn[2], dyn[2] + dyn[5], 16):
        t, v = struct.unpack_from("<qQ", elf, o)
        if t == 0:
            break
        needed.append(v) if t == 1 else tags.__setitem__(t, v)
    cstr = lambda o: elf[o:elf.index(b"\0", o)].decode()
    assert [cstr(va2off(tags[5]) + n) for n in needed] == ["libsencore.so"]
    name = lambda i: cstr(va2off(tags[5]) + struct.unpack_from("<I", elf, va2off(tags[6]) + 24 * i)[0])
    stubs = {"_Z9dmm_allocjPj": STUB, "_Z8dmm_freej": STUB + 16, "sen_dma_transfer": STUB + 32}
    for a in stubs.values():
        mu.mem_write(a, struct.pack("<I", 0xD65F03C0))
    for t, s in ((7, 8), (23, 2)):
        for o in range(va2off(tags[t]), va2off(tags[t]) + tags[s], 24) if t in tags else ():
            where, info, add = struct.unpack_from("<QQq", elf, o)
            val = SOB + add if info & 0xFFFFFFFF == 1027 else stubs[name(info >> 32)]
            mu.mem_write(SOB + where, struct.pack("<Q", val))
    init = [struct.unpack("<Q", mu.mem_read(SOB + tags[25] + o, 8))[0] for o in range(0, tags[27], 8)]
    return mu, SOB, STUB, BUF, PHYS, STACK, STOP, init


def _run_elf(so_path, ram, read_only=False, fail_readback_after=None):
    mu, _SOB, STUB, BUF, PHYS, STACK, STOP, init = _load_elf_arm64(so_path)
    st = {"out": bytearray(), "writes": [], "alloc": 0, "n_writes": 0, "corrupt_next_read": False, "fds": {}, "buf_prot": UC_PROT_READ}
    X = lambda n: getattr(A64, "UC_ARM64_REG_X%d" % n)

    def hook_code(uc, addr, _sz, _):
        if addr == STUB:
            uc.mem_write(uc.reg_read(X(1)), struct.pack("<I", 0x42))
            uc.reg_write(X(0), PHYS)
            st["alloc"] += 1
        elif addr == STUB + 16:
            assert uc.reg_read(X(0)) == 0x42
            uc.reg_write(X(0), 0)
            st["alloc"] -= 1
        elif addr == STUB + 32:
            d, src, dst, n = (uc.reg_read(X(i)) for i in range(4))
            if d == 0:
                assert dst == PHYS and src >= BASE and src + n <= BASE + len(ram)
                data = bytearray(ram[src - BASE:src - BASE + n])
                if st["corrupt_next_read"]:
                    for i in range(len(data)):
                        data[i] ^= 0x55
                    st["corrupt_next_read"] = False
                uc.mem_protect(BUF, 0x2000, UC_PROT_READ | UC_PROT_WRITE)
                uc.mem_write(BUF, bytes(data))
                uc.mem_protect(BUF, 0x2000, st["buf_prot"])
            elif d == 1:
                assert not read_only, "READ-ONLY checker attempted DMA write!"
                assert src == PHYS and n == 64 and (dst & 63) == 0
                old_line = bytes(ram[dst - BASE:dst - BASE + 64])
                new_line = bytes(uc.mem_read(BUF, 64))
                diffs = [i for i in range(64) if old_line[i] != new_line[i]]
                ram[dst - BASE:dst - BASE + 64] = new_line
                st["writes"].append((dst, diffs))
                st["n_writes"] += 1
                if fail_readback_after is not None and st["n_writes"] == fail_readback_after:
                    st["corrupt_next_read"] = True
            else:
                raise AssertionError("bad DMA dir %d" % d)
            uc.reg_write(X(0), 0)

    def hook_svc(uc, _i, _):
        nr, a0, a1, a2, a3, a4, a5 = (uc.reg_read(X(i)) for i in (8, 0, 1, 2, 3, 4, 5))
        if nr == 56:
            raw = uc.mem_read(a1, 128)
            path = raw[:raw.index(0)].decode()
            if path == "/dev/mem":
                if read_only:
                    assert (a2 & 3) == 0, "checker must open /dev/mem O_RDONLY!"
                r = 4
            elif path.endswith("readcheck_result.txt"):
                r = 3
            elif path.startswith("/proc/"):
                r = 5
                st["fds"][5] = [b"im.elf\x00", 0]
            else:
                r = -2
        elif nr == 63:
            if a0 in st["fds"]:
                buf, pos = st["fds"][a0]
                chunk = buf[pos:pos + a2]
                if chunk:
                    uc.mem_write(a1, chunk)
                st["fds"][a0][1] = pos + len(chunk)
                r = len(chunk)
            else:
                r = 0
        elif nr == 64:
            if a0 == 3:
                st["out"].extend(uc.mem_read(a1, a2))
            r = a2
        elif nr == 57:
            st["fds"].pop(a0, None)
            r = 0
        elif nr == 222:
            assert a4 == 4 and a5 == PHYS
            if read_only:
                assert a2 == 1
            st["buf_prot"] = (UC_PROT_READ | UC_PROT_WRITE) if (a2 & 2) else UC_PROT_READ
            uc.mem_protect(BUF, 0x2000, st["buf_prot"])
            r = BUF
        elif nr in (61, 78, 160, 215, 172, 173, 174, 175, 176, 177):
            r = 0 if nr != 172 else 100
        else:
            raise AssertionError("unexpected syscall %d" % nr)
        uc.reg_write(X(0), r & 0xFFFFFFFFFFFFFFFF)

    mu.hook_add(UC_HOOK_CODE, hook_code, begin=STUB, end=STUB + 64)
    mu.hook_add(UC_HOOK_INTR, hook_svc)
    for fn in init:
        mu.reg_write(A64.UC_ARM64_REG_SP, STACK + 0xF0000)
        mu.reg_write(A64.UC_ARM64_REG_X30, STOP)
        mu.emu_start(fn, STOP)
    assert st["alloc"] == 0
    return st["out"].decode(), st


def _synth_buffer(designs):
    max_end = max(int(e["ram_address"], 16) + 16 for d in designs for e in d["sites"] + d["guards"])
    buf = bytearray((max_end - BASE + 0x1FFF) & ~0xFFF)
    for d in designs:
        for s in d["sites"]:
            a = int(s["ram_address"], 16) - BASE
            buf[a:a + 4] = bytes.fromhex(s["old"])
        for g in d["guards"]:
            a = int(g["ram_address"], 16) - BASE
            b = bytes.fromhex(g["bytes"])
            buf[a:a + len(b)] = b
    return bytes(buf)


def _setup_arm32(ram_bytes):
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    mu.reg_write(R32.UC_ARM_REG_C1_C0_2, mu.reg_read(R32.UC_ARM_REG_C1_C0_2) | (0xF << 20))
    mu.reg_write(R32.UC_ARM_REG_FPEXC, 0x40000000)
    fw_start = BASE & ~0xFFF
    fw_size = (BASE - fw_start + len(ram_bytes) + 0xFFF) & ~0xFFF
    fw_end = fw_start + fw_size
    for r_lo, r_hi, prot in (
        (fw_start, 0xAE4000, UC_PROT_ALL),
        (0xAE4000, 0xEF8000, UC_PROT_READ),
        (0xEF8000, fw_end, UC_PROT_READ | UC_PROT_WRITE),
    ):
        a, b = max(r_lo, fw_start), min(r_hi, fw_end)
        if b > a:
            mu.mem_map(a, b - a, prot)
    mu.mem_write(BASE, ram_bytes)
    for base_m, sz in ((0x012A4000, 0x2000), (0x20000000, 0x40000), (0x20100000, 0x10000), (0x30000000, 0x10000)):
        mu.mem_map(base_m, sz)
    return mu


def _write_f64(uc, reg, val):
    uc.reg_write(reg, struct.unpack("<Q", struct.pack("<d", float(val)))[0])


class DesqueezeOsdS3Tests(unittest.TestCase):
    def test_designs_headers_pins_and_disjointness(self):
        d_af = json.loads((DES / "desqueeze_af_s3_v1.json").read_text(encoding="utf-8"))
        d_17x = json.loads((DES / "anamorphic_17x_s3_v1.json").read_text(encoding="utf-8"))
        self.assertEqual(len(d_af["sites"]), 95)
        self.assertEqual(len(d_af["guards"]), 6)
        self.assertEqual(len(d_17x["sites"]), 65)
        self.assertEqual(len(d_17x["guards"]), 8)
        self.assertEqual(d_af["artifact_sha256"], d_17x["artifact_sha256"])

        for h in ("expected_words_desqueeze_af_s3_v1.h", "expected_words_anamorphic_17x_s3_v1.h"):
            self.assertTrue((HLP / h).is_file(), h)

        for step in ("d43", "d44", "d45", "d46", "d47", "d48"):
            name, sha, _ = s3_run.WRITE_STEPS[step]
            so = HS3 / name
            self.assertTrue(so.is_file(), name)
            self.assertLessEqual(so.stat().st_size, 65520, name)
            self.assertEqual(c.sha256(so.read_bytes()), sha, step)
            self.assertEqual(s3_run.LEVELS[step], 3300 + int(step[1:]))
            self.assertEqual(_elf_needed(so), ["libsencore.so"], step)

        af_addrs = {int(s["ram_address"], 16) for s in d_af["sites"]}
        x_addrs = {int(s["ram_address"], 16) for s in d_17x["sites"]}
        self.assertFalse(af_addrs & x_addrs)
        af_c0, af_c1 = (int(x, 16) for x in d_af["cave_range"])
        x_c0, x_c1 = (int(x, 16) for x in d_17x["cave_range"])
        self.assertGreaterEqual(af_c0, 0x00AE39A0)
        self.assertLessEqual(af_c1 + 16, 0x00AE3B40)
        self.assertEqual(int(d_af["guards"][0]["ram_address"], 16), 0x00AE3990)
        self.assertEqual(int(d_af["guards"][1]["ram_address"], 16), af_c1)
        self.assertGreaterEqual(x_c0, 0x00AE3B50)
        self.assertLessEqual(x_c1 + 16, 0x00AE3CF0)
        self.assertEqual(int(d_17x["guards"][0]["ram_address"], 16), 0x00AE3B40)
        self.assertEqual(int(d_17x["guards"][1]["ram_address"], 16), x_c1)
        self.assertGreater(af_c0, 0x00AE3974)
        self.assertLess(x_c1, 0x00AE3D00)
        self.assertLess(x_c1, 0x00AE4000)
        # Disjoint from brawmeta_s3_v1 (0xae2f50..0xae3974), hdmi32_pro_s3_v1 (0xae2f70..0xae3180), lcdratio32_s3_v1 (0x1e4f98), hfr-fallback (0xae3d00..0xae3e10), ddxbase_s3_v1 (0xae3f30..), ogsq_s3_v5
        for a in af_addrs | x_addrs:
            self.assertFalse(0x00AE2F50 <= a < 0x00AE3974, hex(a))
        for other in ("ddxbase_s3_cave_v1.json", "ddxbase_s3_commit_v1.json", "ogsq_s3_v5.json", "brawmeta_s3_v1.json", "brawhooks_s3_v1.json", "ibisroll_s3_v1.json"):
            p = DES / other
            if p.is_file():
                od = json.loads(p.read_text(encoding="utf-8"))
                oa = {int(s.get("ram_address", s.get("address", "0x0")), 16) for s in od.get("sites", [])}
                self.assertFalse((af_addrs | x_addrs) & oa, f"overlap with {other}")
        self.assertNotIn(0x1E4F98, af_addrs | x_addrs)
        # Disjoint from hdmi32_s3_v1 sites (0x1e4fd8..0x1e4fec, 0x1e53b4..0x1e54b4, 0x1e4e78..0x1e4ee4)
        self.assertNotIn(0x1E4E78, x_addrs)
        self.assertNotIn(0x1E53B4, x_addrs)

        for p in (
            DES / "desqueeze_af_s3_v1.json",
            DES / "anamorphic_17x_s3_v1.json",
            ROOT / "windows/tools/modding/s3/gen_s3_desqueeze_osd.py",
            ROOT / "contrib/a7siii/desqueeze_osd/README.md",
        ):
            txt = p.read_text(encoding="utf-8")
            self.assertNotIn("/U" "sers/", txt, str(p))
            self.assertNotIn(".para" "dev", txt, str(p))
            self.assertNotIn("Co-Authored-By", txt, str(p))

    def test_wiring_plans_verdicts_kit_options_and_launchers(self):
        self.assertEqual(s3_apply.STEPS["desqueeze-af-check"], ("d43",))
        self.assertEqual(s3_apply.STEPS["desqueeze-af"], ("d43", "d44"))
        self.assertEqual(s3_apply.STEPS["desqueeze-af-putback"], ("d45",))
        self.assertEqual(s3_apply.STEPS["anamorphic-17x-check"], ("d46",))
        self.assertEqual(s3_apply.STEPS["anamorphic-17x"], ("d46", "d47"))
        self.assertEqual(s3_apply.STEPS["anamorphic-17x-putback"], ("d48",))
        self.assertEqual(s3_apply.plan_for(s3_apply.STEPS["desqueeze-af"], True), ("d43", "d44"))
        self.assertEqual(s3_apply.plan_for(s3_apply.STEPS["anamorphic-17x"], True), ("d46", "d47"))
        self.assertEqual(s3_apply.plan_for(s3_apply.STEPS["desqueeze-af-putback"], False), ("d45",))
        self.assertEqual(s3_apply.plan_for(s3_apply.STEPS["anamorphic-17x-putback"], False), ("d48",))
        self.assertEqual(s3_apply.plan_for(s3_apply.STEPS["apply"] + s3_apply.STEPS["desqueeze-af"], True)[0], "check")

        saved_which = s3_run.WHICH
        try:
            for step, lvl in (("d43", 43), ("d46", 46)):
                s3_run.WHICH = step
                for verdict, want_out, want_ok in (
                    (f"== level {lvl} verdict: READY: every guard is as in the file", "CHECK READY", True),
                    (f"== level {lvl} verdict: APPLIED: every guard is as in the file", "CHECK APPLIED", True),
                    (f"== level {lvl} verdict: NOT READY: see the lines above", "CHECK NOT READY", False),
                ):
                    blob = (f"readcheck 1 level {lvl}\n{verdict}\n== done\n").encode()
                    r = s3_run.write_result(blob)
                    self.assertTrue(r["header_ok"] and r["complete"])
                    self.assertEqual(r["s3"]["outcome"], want_out)
                    self.assertEqual(r["s3"]["ok"], want_ok)
        finally:
            s3_run.WHICH = saved_which

        ko = json.loads((ROOT / "desktop/kit_options.json").read_text(encoding="utf-8"))
        action_args = [tuple(a["args"]) for a in ko["actions"]]
        for want in (
            ("desqueeze-af-check",), ("desqueeze-af",), ("desqueeze-af-putback",),
            ("anamorphic-17x-check",), ("anamorphic-17x",), ("anamorphic-17x-putback",),
        ):
            self.assertIn(want, action_args)
        self.assertIn("--desqueeze-af", ko["extra"])
        self.assertIn("--anamorphic-17x", ko["extra"])
        for name in (
            "desqueeze_af_check", "desqueeze_af_apply", "desqueeze_af_putback",
            "anamorphic_17x_check", "anamorphic_17x_apply", "anamorphic_17x_putback",
        ):
            self.assertTrue((ROOT / "macos" / (name + ".command")).is_file(), name)
            self.assertTrue((ROOT / "windows" / (name + ".cmd")).is_file(), name)

    @unittest.skipUnless(HAS_CRYPTO, "pycryptodomex/pycryptodome not installed")
    def test_apply_cli_dry_run_and_selftest(self):
        for args in (
            ["desqueeze-af-check", "--dry-run"],
            ["desqueeze-af", "--selftest"],
            ["desqueeze-af-putback", "--selftest"],
            ["anamorphic-17x-check", "--dry-run"],
            ["anamorphic-17x", "--selftest"],
            ["anamorphic-17x-putback", "--selftest"],
            ["apply", "--desqueeze-af", "--dry-run"],
            ["putback", "--desqueeze-af", "--dry-run"],
            ["apply", "--anamorphic-17x", "--dry-run"],
            ["putback", "--anamorphic-17x", "--dry-run"],
            ["apply", "--desqueeze-af", "--anamorphic-17x", "--dry-run"],
        ):
            r = subprocess.run(
                [sys.executable, "-I", "-B", str(CT6 / "s3_apply.py")] + args,
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r.returncode, 0, f"{args}: {r.stdout}\n{r.stderr}")

    @unittest.skipUnless(HAS_UNICORN, "unicorn not installed")
    def test_aarch64_elf_emulation_full_lifecycle(self):
        d_af = json.loads((DES / "desqueeze_af_s3_v1.json").read_text(encoding="utf-8"))
        d_17x = json.loads((DES / "anamorphic_17x_s3_v1.json").read_text(encoding="utf-8"))
        cp_path = _find_cpapp()
        if cp_path is not None:
            stock = cp_path.read_bytes()
            self.assertEqual(hashlib.sha256(stock).hexdigest(), d_af["artifact_sha256"])
        else:
            stock = _synth_buffer((d_af, d_17x))

        d43, d44, d45 = (HS3 / s3_run.WRITE_STEPS[s][0] for s in ("d43", "d44", "d45"))
        d46, d47, d48 = (HS3 / s3_run.WRITE_STEPS[s][0] for s in ("d46", "d47", "d48"))

        for design, chk, app, put in (
            (d_af, d43, d44, d45),
            (d_17x, d46, d47, d48),
        ):
            ram = bytearray(stock)
            out, _ = _run_elf(chk, ram, read_only=True)
            self.assertIn("verdict: READY: every guard is as in the file and every site holds the stock bytes", out)
            self.assertEqual(bytes(ram), stock)

            out, st = _run_elf(app, ram)
            self.assertIn("DONE: every site holds the target bytes (apply)", out)
            self.assertEqual(len(st["writes"]), len(design["sites"]))

            out, _ = _run_elf(chk, ram, read_only=True)
            self.assertIn("verdict: APPLIED: every guard is as in the file and every site holds the design's bytes", out)

            out, st2 = _run_elf(app, ram)
            self.assertIn("NOTHING TO DO", out)
            self.assertEqual(len(st2["writes"]), 0)

            out, st_pb = _run_elf(put, ram)
            self.assertIn("DONE: every site holds the target bytes (put back)", out)
            self.assertEqual(len(st_pb["writes"]), len(design["sites"]))
            self.assertEqual(bytes(ram), stock)

            out, st_pb2 = _run_elf(put, ram)
            self.assertIn("NOTHING TO DO", out)
            self.assertEqual(len(st_pb2["writes"]), 0)

            g0 = int(design["guards"][0]["ram_address"], 16) - BASE
            bad = bytearray(stock)
            bad[g0] ^= 0xFF
            out_gchk, _ = _run_elf(chk, bad, read_only=True)
            self.assertIn("NOT READY", out_gchk)
            snap_bad = bytes(bad)
            out_gapp, st_gapp = _run_elf(app, bad)
            self.assertEqual(len(st_gapp["writes"]), 0)
            self.assertEqual(bytes(bad), snap_bad)
            self.assertIn("nothing is written", out_gapp)

            for k in (1, 5, len(design["sites"])):
                rb = bytearray(stock)
                out_rb, _ = _run_elf(app, rb, fail_readback_after=k)
                self.assertEqual(bytes(rb), stock)
                self.assertTrue("put back" in out_rb or "rolled" in out_rb or "did not stick" in out_rb, out_rb)

        # Verify Unicorn UC_PROT_READ catches guest writes to the read-only DMA buffer
        probe = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        probe.mem_map(0x10000000, 0x1000)
        probe.mem_map(0x30000000, 0x1000, UC_PROT_READ)
        probe.mem_write(0x10000000, struct.pack("<II", 0x39000020, 0xD65F03C0))  # strb w0, [x1]; ret
        probe.reg_write(A64.UC_ARM64_REG_X0, 0xEE)
        probe.reg_write(A64.UC_ARM64_REG_X1, 0x30000000)
        with self.assertRaises(UcError) as ctx:
            probe.emu_start(0x10000000, 0x10000008)
        self.assertEqual(ctx.exception.errno, UC_ERR_WRITE_PROT)

    @unittest.skipUnless(HAS_UNICORN, "unicorn not installed")
    def test_arm32_thumb2_cpapp_end_to_end(self):
        cp_path = _find_cpapp()
        if cp_path is None:
            self.skipTest("A7S III 5.01 cpapp-b.bin not present (set A7S3_CPAPP_B to enable real-firmware ARM32 emulation)")
        stock = cp_path.read_bytes()
        d_af = json.loads((DES / "desqueeze_af_s3_v1.json").read_text(encoding="utf-8"))
        self.assertEqual(hashlib.sha256(stock).hexdigest(), d_af["artifact_sha256"])

        ram = bytearray(stock)
        _run_elf(HS3 / s3_run.WRITE_STEPS["d44"][0], ram)
        _run_elf(HS3 / s3_run.WRITE_STEPS["d47"][0], ram)
        patched = bytes(ram)

        # Verify XN=1 enforcement on .rodata (>= 0xae4000) catches any non-.text cave placement
        for xn_target in (0x00AE4000, 0x00B79420, 0x00B796A0):
            mu_xn = _setup_arm32(patched)
            with self.assertRaises(UcError) as ctx:
                mu_xn.emu_start(xn_target | 1, 0x3000F000, count=10)
            self.assertEqual(ctx.exception.errno, UC_ERR_FETCH_PROT)

        # 1. cpActAfWindow hook @ 0x12853c (r0=panel, r1=aspect_enum-1; d8=src_h, d9=h, d10=y1, d0=640.0, d1=w/src_w, d2=x_640)
        def call_af(panel_idx, aspect_enum, x_640, y1, w, h, src_w=1920.0, src_h=1080.0):
            mu = _setup_arm32(patched)
            SP = 0x20020000
            mu.reg_write(R32.UC_ARM_REG_SP, SP)
            mu.reg_write(R32.UC_ARM_REG_R0, panel_idx)
            mu.reg_write(R32.UC_ARM_REG_R1, aspect_enum - 1)
            _write_f64(mu, R32.UC_ARM_REG_D0, 640.0)
            _write_f64(mu, R32.UC_ARM_REG_D1, w / src_w)
            _write_f64(mu, R32.UC_ARM_REG_D2, x_640)
            _write_f64(mu, R32.UC_ARM_REG_D8, src_h)
            _write_f64(mu, R32.UC_ARM_REG_D9, h)
            _write_f64(mu, R32.UC_ARM_REG_D10, y1)
            mu.emu_start(0x12853C | 1, 0x128616)
            return mu.reg_read(R32.UC_ARM_REG_R0)

        # aspect_enum=4 (idx 3 -> 16:9 rect on panel 0: (0, 60, 640, 360) for src_h=1080 => y1=135, h=810)
        self.assertEqual(call_af(0, 4, 0.0, 135.0, 1920.0, 810.0), 1)
        # HDMI panel 2 full-height 3:2/de-squeeze box (x=80, y=0, w=480, h=480 -> src y1=0, h=1080)
        self.assertEqual(call_af(2, 4, 80.0, 0.0, 1440.0, 1080.0), 1)
        # 2B de-squeeze LCD box (x=90, w=460 -> 460 + 2*90 = 640 in [632..648], y_480=120, h_480=240)
        self.assertEqual(call_af(0, 4, 90.0, 270.0, 1380.0, 540.0), 1)
        # Out-of-bounds rejected
        self.assertEqual(call_af(2, 4, 500.0, 0.0, 1200.0, 1080.0), 0)

        # 2. cpActTrackingFrame hook @ 0x129934 (r0=aspect_enum, r5=panel_idx; d8=src_h, d9=y1, d10=h, d11=x_640, d13=w/src_w, d14=640.0)
        def call_trk(panel_idx, aspect_enum, x_640, y1, w, h, src_w=1920.0, src_h=1080.0):
            mu = _setup_arm32(patched)
            SP = 0x20020000
            mu.reg_write(R32.UC_ARM_REG_SP, SP)
            mu.reg_write(R32.UC_ARM_REG_R0, aspect_enum)
            mu.reg_write(R32.UC_ARM_REG_R5, panel_idx)
            _write_f64(mu, R32.UC_ARM_REG_D8, src_h)
            _write_f64(mu, R32.UC_ARM_REG_D9, y1)
            _write_f64(mu, R32.UC_ARM_REG_D10, h)
            _write_f64(mu, R32.UC_ARM_REG_D11, x_640)
            _write_f64(mu, R32.UC_ARM_REG_D13, w / src_w)
            _write_f64(mu, R32.UC_ARM_REG_D14, 640.0)
            mu.emu_start(0x129934 | 1, 0x129A0A)
            return mu.reg_read(R32.UC_ARM_REG_R0)

        self.assertEqual(call_trk(0, 4, 0.0, 135.0, 1920.0, 810.0), 1)
        self.assertEqual(call_trk(2, 4, 80.0, 0.0, 1440.0, 1080.0), 1)
        self.assertEqual(call_trk(0, 4, 90.0, 270.0, 1380.0, 540.0), 1)
        self.assertEqual(call_trk(0, 4, -50.0, 135.0, 1920.0, 810.0), 0)

        # 3. SetDeSqueeze (0x60be74): stock cmp r1, #5 -> patched cmp r1, #6 (allows code 5 = 1.7x; rejects 6)
        for img, code, expect_pc in (
            (stock, 4, 0x60BE9C),
            (stock, 5, 0x60BE80),
            (patched, 4, 0x60BE9C),
            (patched, 5, 0x60BE9C),
            (patched, 6, 0x60BE80),
        ):
            mu = _setup_arm32(img)
            mu.mem_write(0x20100000, bytes([code, 0]))
            mu.reg_write(R32.UC_ARM_REG_SP, 0x20020000)
            mu.reg_write(R32.UC_ARM_REG_R0, 0x20100000)
            mu.emu_start(0x60BE72 | 1, expect_pc)
            self.assertEqual(mu.reg_read(R32.UC_ARM_REG_PC), expect_pc)

        # 4. desqueeze_ratio (0x1e4e50): stock codes 1..4 (1.3x, 1.5x, 1.8x, 2.0x) preserved + code 5 (1.7x) added!
        def call_lcd_dsq(img, code, aspect=2, drv_mode=0xE011, lcd32=False):
            buf = bytearray(img)
            if lcd32:
                buf[0x1E4F9A - BASE] = 2
            mu = _setup_arm32(bytes(buf))
            mu.mem_write(DRV_GLOBAL, struct.pack("<H", drv_mode))
            OBJ, VTAB, CODE_PTR, SP, OUT, STUB, STOP = 0x20100000, 0x20101000, 0x20102000, 0x20020000, 0x20030000, 0x30001000, 0x3000F000
            mu.mem_write(CODE_PTR, bytes([code]))
            mu.mem_write(OBJ, struct.pack("<I", VTAB))
            mu.mem_write(VTAB + 0x798, struct.pack("<I", STUB | 1))
            mu.mem_write(VTAB + 0x6C8, struct.pack("<I", (STUB + 16) | 1))
            mu.mem_write(STUB, b"\x70\x47")
            mu.mem_write(STUB + 16, b"\x70\x47")
            def hook_stub(uc, addr, _sz, _):
                if addr == STUB:
                    uc.reg_write(R32.UC_ARM_REG_R0, CODE_PTR)
                elif addr == STUB + 16:
                    uc.reg_write(R32.UC_ARM_REG_R0, 0)
            mu.hook_add(UC_HOOK_CODE, hook_stub, begin=STUB, end=STUB + 32)
            mu.mem_write(OUT, struct.pack("<HHHH", 0, 0, 1920, 1080))
            mu.mem_write(SP + 8, struct.pack("<III", OUT, OBJ, 0))
            mu.reg_write(R32.UC_ARM_REG_SP, SP)
            mu.reg_write(R32.UC_ARM_REG_LR, STOP | 1)
            mu.reg_write(R32.UC_ARM_REG_R1, (1080 << 16) | 1920)
            mu.reg_write(R32.UC_ARM_REG_R3, aspect)
            mu.emu_start(0x1E4E50 | 1, STOP)
            return struct.unpack("<HHHH", mu.mem_read(OUT, 8))

        # Stock codes 1..4 on 16:9 untouched
        for code, h in ((1, 832), (2, 720), (3, 600), (4, 720)):
            self.assertEqual(call_lcd_dsq(stock, code)[3], h)
            self.assertEqual(call_lcd_dsq(patched, code)[3], h)
        # Code 5 (1.7x): stock rejects (1080), patched gives 45/136 -> 636 on 16:9; 20/51 -> 752 on 3:2 (lcd32 or 0x8c0/0x820); 90/289 -> 596 on 17:9
        self.assertEqual(call_lcd_dsq(stock, 5)[3], 1080)
        self.assertEqual(call_lcd_dsq(patched, 5, aspect=2, drv_mode=0xE011, lcd32=False)[3], 636)
        self.assertEqual(call_lcd_dsq(patched, 5, aspect=2, drv_mode=0xE011, lcd32=True)[3], 752)
        self.assertEqual(call_lcd_dsq(patched, 5, aspect=2, drv_mode=0x08C0, lcd32=False)[3], 752)
        self.assertEqual(call_lcd_dsq(patched, 5, aspect=2, drv_mode=0x0820, lcd32=False)[3], 752)
        self.assertEqual(call_lcd_dsq(patched, 5, aspect=5, drv_mode=0xE011, lcd32=False)[3], 596)

        # 5. hdmi_desqueeze_ratio (0x1e5364): stock codes 1..4 preserved + code 5 (1.7x) added!
        def call_hdmi_dsq(img, code, scan_type=0x17, aspect_ret=2, drv_mode=0xE011, hdmi32=False):
            buf = bytearray(img)
            if hdmi32:
                buf[0x1E4FE2 - BASE] = 0xEC
            mu = _setup_arm32(bytes(buf))
            mu.mem_write(DRV_GLOBAL, struct.pack("<H", drv_mode))
            OBJ, VTAB, CODE_PTR, SP, OUT, STUB, STOP = 0x20100000, 0x20101000, 0x20102000, 0x20020000, 0x20030000, 0x30001000, 0x3000F000
            mu.mem_write(CODE_PTR, bytes([code]))
            mu.mem_write(OBJ, struct.pack("<I", VTAB))
            mu.mem_write(VTAB + 0x798, struct.pack("<I", STUB | 1))
            mu.mem_write(VTAB + 0x490, struct.pack("<I", (STUB + 16) | 1))
            mu.mem_write(VTAB + 0x450, struct.pack("<I", (STUB + 32) | 1))
            mu.mem_write(VTAB + 0x6C8, struct.pack("<I", (STUB + 48) | 1))
            for off in (0, 16, 32, 48):
                mu.mem_write(STUB + off, b"\x70\x47")
            def hook_stub(uc, addr, _sz, _):
                if addr == STUB:
                    uc.reg_write(R32.UC_ARM_REG_R0, CODE_PTR)
                elif addr == STUB + 16:
                    uc.reg_write(R32.UC_ARM_REG_R0, scan_type)
                elif addr == STUB + 32:
                    uc.reg_write(R32.UC_ARM_REG_R0, aspect_ret)
                elif addr == STUB + 48:
                    uc.reg_write(R32.UC_ARM_REG_R0, 0)
            mu.hook_add(UC_HOOK_CODE, hook_stub, begin=STUB, end=STUB + 64)
            mu.mem_write(OUT, struct.pack("<HHHH", 0, 0, 1920, 1080))
            mu.mem_write(SP, struct.pack("<I", OBJ))
            mu.reg_write(R32.UC_ARM_REG_SP, SP)
            mu.reg_write(R32.UC_ARM_REG_LR, STOP | 1)
            mu.reg_write(R32.UC_ARM_REG_R2, (1080 << 16) | 1920)
            mu.reg_write(R32.UC_ARM_REG_R3, OUT)
            mu.emu_start(0x1E5364 | 1, STOP)
            return struct.unpack("<HHHH", mu.mem_read(OUT, 8))

        for code, h in ((1, 832), (2, 720), (3, 600), (4, 720)):
            self.assertEqual(call_hdmi_dsq(patched, code)[3], h)
        self.assertEqual(call_hdmi_dsq(stock, 5)[3], 1080)
        self.assertEqual(call_hdmi_dsq(patched, 5, scan_type=0x17, aspect_ret=2, drv_mode=0xE011, hdmi32=False)[3], 636)
        self.assertEqual(call_hdmi_dsq(patched, 5, scan_type=0x17, aspect_ret=2, drv_mode=0xE011, hdmi32=True)[3], 752)
        self.assertEqual(call_hdmi_dsq(patched, 5, scan_type=1, drv_mode=0x08C0, hdmi32=False)[3], 752)
        self.assertEqual(call_hdmi_dsq(patched, 5, scan_type=0x16, drv_mode=0xE011)[3], 596)
        self.assertEqual(call_hdmi_dsq(patched, 5, scan_type=0x17, aspect_ret=5, drv_mode=0xE011)[3], 596)
        self.assertEqual(call_hdmi_dsq(patched, 5, scan_type=0, drv_mode=0xE011)[3], 1080)


if __name__ == "__main__":
    unittest.main()
