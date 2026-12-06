"""Offline tests and Unicorn emulation for hdmi32_s3_v1 & hdmi32_pro_s3_v1 (A7S III 5.01).

Status: OFFLINE-EMULATED ONLY — NOT YET RUN ON PHYSICAL HARDWARE.

Always runs (no firmware files required):
  - Design JSONs, generated C headers, SHA-256 library pins, ELF DT_NEEDED checks
  - Disjointness from stock/open-gate designs (lcdratio32_s3_v1, lcdcycle_s3_v3, ddxbase_s3_v1, ogsq_s3_v5)
  - s3_run / s3_apply / desktop/kit_options.json / launcher wiring and dry-run/selftest CLI
  - Full AArch64 Unicorn emulation of all 6 compiled .so binaries (m43..m48):
    read-only check, apply, idempotency, putback, guard/site refusals, and readback-failure rollbacks

Runs additionally when A7S III 5.01 cpapp-b.bin is provided via A7S3_CPAPP_B / S3_CPAPP (or windows/work/extracted/...):
  - Full ARM32 Thumb-2 Unicorn execution on real cpapp-b.bin patched by m44 + m47 ELFs:
    picture_ratio (0x1e4f64), desqueeze_ratio (0x1e4e50, codes 1..4 incl. stock 1.8x),
    hdmi_desqueeze_ratio (0x1e5364), 2.0x 4:3 centre crop disable (0x6122b8),
    pillarbox_rect_3x2, should_apply_3x2, VDF Cinema OSD hook (0x1e517c), and chunk 0x17 OSD hook (0x61033c).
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


class Hdmi32S3Tests(unittest.TestCase):
    def test_designs_headers_pins_and_disjointness(self):
        d_base = json.loads((DES / "hdmi32_s3_v1.json").read_text(encoding="utf-8"))
        d_pro = json.loads((DES / "hdmi32_pro_s3_v1.json").read_text(encoding="utf-8"))
        self.assertEqual(len(d_base["sites"]), 24)
        self.assertEqual(len(d_base["guards"]), 12)
        self.assertEqual(len(d_pro["sites"]), 60)
        self.assertEqual(len(d_pro["guards"]), 7)
        self.assertEqual(d_base["artifact_sha256"], d_pro["artifact_sha256"])
        c0, c1 = (int(x, 16) for x in d_pro["summary"]["cave_range"])
        self.assertGreaterEqual(c0, 0x00AE2F80)
        self.assertLessEqual(c1, 0x00AE3180)
        self.assertLess(c1, 0x00AE4000)
        self.assertEqual(int(d_pro["guards"][0]["ram_address"], 16), 0x00AE2F70)

        for h in ("expected_words_hdmi32_s3_v1.h", "expected_words_hdmi32_pro_s3_v1.h"):
            self.assertTrue((HLP / h).is_file(), h)

        for step in ("m43", "m44", "m45", "m46", "m47", "m48"):
            name, sha, _ = s3_run.WRITE_STEPS[step]
            so = HS3 / name
            self.assertTrue(so.is_file(), name)
            self.assertEqual(c.sha256(so.read_bytes()), sha, step)
            self.assertEqual(s3_run.LEVELS[step], 3200 + int(step[1:]))
            self.assertEqual(_elf_needed(so), ["libsencore.so"], step)

        # Disjointness between hdmi32, hdmi32_pro, lcdratio32_s3_v1 (0x1e4f98), ddxbase_s3_v1, and ogsq_s3_v5
        base_addrs = {int(s["ram_address"], 16) for s in d_base["sites"]}
        pro_addrs = {int(s["ram_address"], 16) for s in d_pro["sites"]}
        self.assertFalse(base_addrs & pro_addrs)
        for other in ("ddxbase_s3_cave_v1.json", "ddxbase_s3_commit_v1.json", "ogsq_s3_v5.json"):
            p = DES / other
            if p.is_file():
                od = json.loads(p.read_text(encoding="utf-8"))
                oa = {int(s.get("ram_address", s.get("address", "0x0")), 16) for s in od.get("sites", [])}
                self.assertFalse((base_addrs | pro_addrs) & oa, f"overlap with {other}")
        self.assertNotIn(0x1E4F98, base_addrs | pro_addrs)

        # Check zero local machine paths or banned attribution
        for p in (
            DES / "hdmi32_s3_v1.json",
            DES / "hdmi32_pro_s3_v1.json",
            ROOT / "windows/tools/modding/s3/gen_s3_hdmi32.py",
            ROOT / "contrib/a7siii/hdmi32/README.md",
        ):
            txt = p.read_text(encoding="utf-8")
            self.assertNotIn("/Users/", txt, str(p))
            self.assertNotIn(".paradev", txt, str(p))
            self.assertNotIn("Co-Authored-By", txt, str(p))

    def test_wiring_plans_verdicts_kit_options_and_launchers(self):
        self.assertEqual(s3_apply.STEPS["hdmi32-check"], ("m43",))
        self.assertEqual(s3_apply.STEPS["hdmi32"], ("m43", "m44"))
        self.assertEqual(s3_apply.STEPS["hdmi32-putback"], ("m45",))
        self.assertEqual(s3_apply.STEPS["hdmi32-pro-check"], ("m46",))
        self.assertEqual(s3_apply.STEPS["hdmi32-pro"], ("m46", "m47"))
        self.assertEqual(s3_apply.STEPS["hdmi32-pro-putback"], ("m48",))
        self.assertEqual(s3_apply.plan_for(s3_apply.STEPS["hdmi32"], True), ("m43", "m44"))
        self.assertEqual(s3_apply.plan_for(s3_apply.STEPS["hdmi32-pro"], True), ("m46", "m47"))
        self.assertEqual(s3_apply.plan_for(s3_apply.STEPS["hdmi32-putback"], False), ("m45",))
        self.assertEqual(s3_apply.plan_for(s3_apply.STEPS["hdmi32-pro-putback"], False), ("m48",))
        self.assertEqual(s3_apply.plan_for(s3_apply.STEPS["apply"] + s3_apply.STEPS["hdmi32"], True)[0], "check")

        saved_which = s3_run.WHICH
        try:
            for step, lvl in (("m43", 43), ("m46", 46)):
                s3_run.WHICH = step
                for verdict, want_out, want_ok in (
                    (f"== level {lvl} verdict: READY: all guards and sites stock", "CHECK READY", True),
                    (f"== level {lvl} verdict: APPLIED: all guards and sites target", "CHECK APPLIED", True),
                    (f"== level {lvl} verdict: NOT READY: guard mismatch", "CHECK NOT READY", False),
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
            ("hdmi32-check",), ("hdmi32",), ("hdmi32-putback",),
            ("hdmi32-pro-check",), ("hdmi32-pro",), ("hdmi32-pro-putback",),
        ):
            self.assertIn(want, action_args)
        self.assertIn("--hdmi32", ko["extra"])
        self.assertIn("--hdmi32-pro", ko["extra"])
        for name in (
            "hdmi32_check", "hdmi32_apply", "hdmi32_putback",
            "hdmi32_pro_check", "hdmi32_pro_apply", "hdmi32_pro_putback",
        ):
            self.assertTrue((ROOT / "macos" / (name + ".command")).is_file(), name)
            self.assertTrue((ROOT / "windows" / (name + ".cmd")).is_file(), name)

    @unittest.skipUnless(HAS_CRYPTO, "pycryptodomex/pycryptodome not installed")
    def test_apply_cli_dry_run_and_selftest(self):
        for args in (
            ["hdmi32-check", "--dry-run"],
            ["hdmi32", "--selftest"],
            ["hdmi32-putback", "--selftest"],
            ["hdmi32-pro-check", "--dry-run"],
            ["hdmi32-pro", "--selftest"],
            ["hdmi32-pro-putback", "--selftest"],
            ["apply", "--hdmi32", "--dry-run"],
            ["putback", "--hdmi32", "--dry-run"],
            ["apply", "--hdmi32-pro", "--dry-run"],
            ["putback", "--hdmi32-pro", "--dry-run"],
        ):
            r = subprocess.run(
                [sys.executable, "-I", "-B", str(CT6 / "s3_apply.py")] + args,
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r.returncode, 0, f"{args}: {r.stdout}\n{r.stderr}")

    @unittest.skipUnless(HAS_UNICORN, "unicorn not installed")
    def test_aarch64_elf_emulation_full_lifecycle(self):
        d_base = json.loads((DES / "hdmi32_s3_v1.json").read_text(encoding="utf-8"))
        d_pro = json.loads((DES / "hdmi32_pro_s3_v1.json").read_text(encoding="utf-8"))
        cp_path = _find_cpapp()
        if cp_path is not None:
            stock = cp_path.read_bytes()
            self.assertEqual(hashlib.sha256(stock).hexdigest(), d_base["artifact_sha256"])
        else:
            stock = _synth_buffer((d_base, d_pro))

        m43, m44, m45 = (HS3 / s3_run.WRITE_STEPS[s][0] for s in ("m43", "m44", "m45"))
        m46, m47, m48 = (HS3 / s3_run.WRITE_STEPS[s][0] for s in ("m46", "m47", "m48"))

        for design, chk, app, put in (
            (d_base, m43, m44, m45),
            (d_pro, m46, m47, m48),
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

            # Idempotent 2nd apply -> NOTHING TO DO
            out, st2 = _run_elf(app, ram)
            self.assertIn("NOTHING TO DO", out)
            self.assertEqual(len(st2["writes"]), 0)

            # Putback -> restores exact stock bytes, idempotent 2nd run
            out, st_pb = _run_elf(put, ram)
            self.assertIn("DONE: every site holds the target bytes (put back)", out)
            self.assertEqual(len(st_pb["writes"]), len(design["sites"]))
            self.assertEqual(bytes(ram), stock)

            out, st_pb2 = _run_elf(put, ram)
            self.assertIn("NOTHING TO DO", out)
            self.assertEqual(len(st_pb2["writes"]), 0)

            # Guard corruption -> check says NOT READY, apply refuses with 0 writes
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

            # Readback failure -> rolls back cleanly to stock
            for k in (1, min(3, len(design["sites"])), len(design["sites"])):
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
        d_base = json.loads((DES / "hdmi32_s3_v1.json").read_text(encoding="utf-8"))
        self.assertEqual(hashlib.sha256(stock).hexdigest(), d_base["artifact_sha256"])

        ram = bytearray(stock)
        _run_elf(HS3 / s3_run.WRITE_STEPS["m44"][0], ram)
        _run_elf(HS3 / s3_run.WRITE_STEPS["m47"][0], ram)
        patched = bytes(ram)

        # Verify XN=1 enforcement on .rodata (>= 0xae4000) catches any non-.text cave placement
        for xn_target in (0x00AE4000, 0x00B79210):
            mu_xn = _setup_arm32(patched)
            with self.assertRaises(UcError) as ctx:
                mu_xn.emu_start(xn_target | 1, 0x3000F000, count=10)
            self.assertEqual(ctx.exception.errno, UC_ERR_FETCH_PROT)

        # 1. picture_ratio (0x1e4f64): r1=(h<<16)|w, r2=panel_type, r3=aspect_idx, [sp]=fit, [sp+4]=cfg, [sp+8]=out_rect
        def call_picture_ratio(img, panel_w, panel_h, panel_type, aspect_idx, fit):
            mu = _setup_arm32(img)
            SP, OUT, STOP = 0x20020000, 0x20030000, 0x3000F000
            mu.mem_write(SP, struct.pack("<III", fit, 0, OUT))
            mu.mem_write(OUT, b"\xaa" * 8)
            mu.reg_write(R32.UC_ARM_REG_SP, SP)
            mu.reg_write(R32.UC_ARM_REG_LR, STOP | 1)
            mu.reg_write(R32.UC_ARM_REG_R1, (panel_h << 16) | panel_w)
            mu.reg_write(R32.UC_ARM_REG_R2, panel_type)
            mu.reg_write(R32.UC_ARM_REG_R3, aspect_idx)
            mu.emu_start(0x1E4F64 | 1, STOP)
            return struct.unpack("<HHHH", mu.mem_read(OUT, 8))

        # Stock 3:2 on 16:9 HDMI (panel_type=2, aspect_idx=2, fit=0): fills 1920x1080; Patched: 1620x1080 pillarboxed at x=150!
        self.assertEqual(call_picture_ratio(stock, 1920, 1080, 2, 2, 0), (0, 0, 1920, 1080))
        self.assertEqual(call_picture_ratio(patched, 1920, 1080, 2, 2, 0), (150, 0, 1620, 1080))
        self.assertEqual(call_picture_ratio(patched, 3840, 2160, 2, 2, 0), (300, 0, 3240, 2160))
        self.assertEqual(call_picture_ratio(patched, 720, 480, 2, 2, 0), (0, 0, 720, 480))
        # fit=2 -> full 16:9 pass-through; non-3:2 panel_type=1 fit=3 -> letterbox 1440x810
        self.assertEqual(call_picture_ratio(patched, 1920, 1080, 2, 2, 2), (0, 0, 1920, 1080))
        self.assertEqual(call_picture_ratio(patched, 1440, 1080, 1, 2, 3), (0, 135, 1440, 810))

        # 2. desqueeze_ratio (0x1e4e50): r1=(h<<16)|w, r3=aspect, [sp+16]=out, [sp+20]=obj, [sp+24]=interlace
        def call_desqueeze_ratio(img, panel_w, panel_h, aspect, code):
            mu = _setup_arm32(img)
            OBJ, VTAB, CODE_PTR, SP, OUT, STUB, STOP = 0x20100000, 0x20101000, 0x20102000, 0x20020000, 0x20030000, 0x30001000, 0x3000F000
            mu.mem_write(CODE_PTR, bytes([code]))
            mu.mem_write(OBJ, struct.pack("<I", VTAB))
            mu.mem_write(VTAB + 0x798, struct.pack("<I", STUB | 1))
            mu.mem_write(VTAB + 0x6C8, struct.pack("<I", (STUB + 16) | 1))
            # Thumb: movw/movt r0, CODE_PTR; bx lr / movs r0, #0; bx lr
            mu.mem_write(STUB, b"\x42\xf2\x00\x00\xc2\xf2\x10\x00\x70\x47")
            mu.mem_write(STUB + 16, b"\x00\x20\x70\x47")
            def hook_stub(uc, addr, _sz, _):
                if addr == STUB:
                    uc.reg_write(R32.UC_ARM_REG_R0, CODE_PTR)
                elif addr == STUB + 16:
                    uc.reg_write(R32.UC_ARM_REG_R0, 0)
            mu.hook_add(UC_HOOK_CODE, hook_stub, begin=STUB, end=STUB + 32)
            mu.mem_write(SP + 8, struct.pack("<III", OUT, OBJ, 0))
            mu.reg_write(R32.UC_ARM_REG_SP, SP)
            mu.reg_write(R32.UC_ARM_REG_LR, STOP | 1)
            mu.reg_write(R32.UC_ARM_REG_R1, (panel_h << 16) | panel_w)
            mu.reg_write(R32.UC_ARM_REG_R3, aspect)
            mu.emu_start(0x1E4E50 | 1, STOP)
            return struct.unpack("<HHHH", mu.mem_read(OUT, 8))

        # S3 stock 3:2 desqueeze (aspect=2) on 1920x1080 vs hdmi32_s3_v1 (code 1=1.3x, 2=1.5x, 3=1.8x, 4=2.0x)
        # On 1920x1080: stock used 45/104, 3/8, 5/16, 3/8; patched uses 20/39, 4/9, 10/27, 1/3 -> 984, 852, 712, 640
        for code, st_h, pa_h in ((1, 832, 984), (2, 720, 852), (3, 600, 712), (4, 720, 640)):
            self.assertEqual(call_desqueeze_ratio(stock, 1920, 1080, 2, code)[3], st_h)
            self.assertEqual(call_desqueeze_ratio(patched, 1920, 1080, 2, code)[3], pa_h)

        # 3. hdmi_desqueeze_ratio (0x1e5364): r2=(h<<16)|w, r3=out, [sp+8]=obj
        def call_hdmi_desqueeze(img, panel_w, panel_h, code, scan_type=0, aspect_ret=2):
            mu = _setup_arm32(img)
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
            mu.mem_write(OUT, struct.pack("<HHHH", 0, 0, panel_w, panel_h))
            mu.mem_write(SP, struct.pack("<I", OBJ))
            mu.reg_write(R32.UC_ARM_REG_SP, SP)
            mu.reg_write(R32.UC_ARM_REG_LR, STOP | 1)
            mu.reg_write(R32.UC_ARM_REG_R2, (panel_h << 16) | panel_w)
            mu.reg_write(R32.UC_ARM_REG_R3, OUT)
            mu.emu_start(0x1E5364 | 1, STOP)
            return struct.unpack("<HHHH", mu.mem_read(OUT, 8))

        for code, pa_h in ((1, 984), (2, 852), (3, 712), (4, 640)):
            # scan_type=0x17 falls through to [r6]+0x450 aspect_ret=2 (3:2), testing both TBB bypass and ratio table
            self.assertEqual(call_hdmi_desqueeze(patched, 1920, 1080, code, scan_type=0x17, aspect_ret=2)[3], pa_h)
            # scan_type=0 (in 0..7 TBB -> test 1.5x before TBB!)
            if code == 2:
                self.assertEqual(call_hdmi_desqueeze(patched, 1920, 1080, 2, scan_type=1, aspect_ret=2)[3], 852)

        # 4. desqueeze 2.0x 4:3 centre crop (0x6122b8): stock crops width*3/4 on code=4, patched does not
        def call_crop20(img):
            mu = _setup_arm32(img)
            OUT, CFG, OBJ, VTAB, CODE_PTR, STUB, STOP = 0x20030000, 0x20031000, 0x20100000, 0x20101000, 0x20102000, 0x30001000, 0x3000F000
            mu.mem_write(OUT + 8, struct.pack("<HHHHH", 0, 0, 1920, 1080, 1920))
            mu.mem_write(CFG + 0x1E, bytes([2]))
            mu.mem_write(CODE_PTR, bytes([4]))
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
                elif addr == 0x625856 or addr == 0x62817A or addr == 0x628282:
                    uc.reg_write(R32.UC_ARM_REG_R0, 1)
                    uc.reg_write(R32.UC_ARM_REG_PC, uc.reg_read(R32.UC_ARM_REG_LR))
            mu.hook_add(UC_HOOK_CODE, hook_stub, begin=STUB, end=STUB + 32)
            for fn in (0x625856, 0x62817A, 0x628282):
                mu.hook_add(UC_HOOK_CODE, hook_stub, begin=fn, end=fn + 2)
            mu.reg_write(R32.UC_ARM_REG_SP, 0x20020000)
            mu.reg_write(R32.UC_ARM_REG_LR, STOP | 1)
            mu.reg_write(R32.UC_ARM_REG_R0, OUT)
            mu.reg_write(R32.UC_ARM_REG_R1, CFG)
            mu.reg_write(R32.UC_ARM_REG_R2, OBJ)
            mu.reg_write(R32.UC_ARM_REG_R3, 4)
            mu.emu_start(0x6122B8 | 1, STOP)
            return struct.unpack_from("<H", mu.mem_read(OUT + 0x10, 2))[0]

        self.assertEqual(call_crop20(stock), 1440)
        self.assertEqual(call_crop20(patched), 1920)

        # 5. hdmi32_pro_s3_v1 VDF hook (0x1e517c) & chunk 0x17 hook (0x61033c) on patched RAM
        def call_h1_vdf(img, drive_mode, is_dsq=0, hdmi32_off=False):
            buf = bytearray(img)
            if hdmi32_off:
                buf[0x1E4FE2 - BASE] = 0
            mu = _setup_arm32(bytes(buf))
            mu.mem_write(DRV_GLOBAL, struct.pack("<H", drive_mode))
            SP, OBJ = 0x20020000, 0x20100000
            mu.mem_write(SP + 0x40, struct.pack("<H", 0))
            mu.mem_write(SP + 0x48, struct.pack("<HHHH", 0, 0, 1920, 1080))
            def hook_dsq(uc, addr, _sz, _):
                if addr == 0x625856:
                    uc.reg_write(R32.UC_ARM_REG_R0, is_dsq)
                    uc.reg_write(R32.UC_ARM_REG_PC, uc.reg_read(R32.UC_ARM_REG_LR))
            mu.hook_add(UC_HOOK_CODE, hook_dsq, begin=0x625856, end=0x625858)
            mu.reg_write(R32.UC_ARM_REG_SP, SP)
            mu.reg_write(R32.UC_ARM_REG_R11, OBJ)
            mu.emu_start(0x1E517C | 1, 0x1E5244)
            return struct.unpack("<HHHH", mu.mem_read(SP + 0x48, 8))

        # Both open-gate drive modes (0x8c0, 0x820) pillarbox 1920x1080 -> 1620x1080 at x=150
        self.assertEqual(call_h1_vdf(patched, 0x08C0, is_dsq=0, hdmi32_off=True), (150, 0, 1620, 1080))
        self.assertEqual(call_h1_vdf(patched, 0x0820, is_dsq=0, hdmi32_off=True), (150, 0, 1620, 1080))
        # When hdmi32_s3_v1 byte 0x1e4fe2 != 0 (combined), active even on other drive mode
        self.assertEqual(call_h1_vdf(patched, 0xE011, is_dsq=0, hdmi32_off=False), (150, 0, 1620, 1080))
        # Inactive when neither hdmi32 nor open-gate drive mode (falls back to 0x1e5180 stock -> reaches 0x1e5184)
        mu_st = _setup_arm32(bytes(bytearray(patched[:0x1E4FE2 - BASE] + b"\x00" + patched[0x1E4FE2 - BASE + 1:])))
        mu_st.mem_write(DRV_GLOBAL, struct.pack("<H", 0xE011))
        mu_st.mem_write(0x20020040, struct.pack("<H", 0))
        mu_st.reg_write(R32.UC_ARM_REG_SP, 0x20020000)
        mu_st.emu_start(0x1E517C | 1, 0x1E5184)
        self.assertEqual(mu_st.reg_read(R32.UC_ARM_REG_PC), 0x1E5184)

        def call_h2_chunk17(img, aspect_val, is_dsq=0):
            mu = _setup_arm32(img)
            mu.mem_write(DRV_GLOBAL, struct.pack("<H", 0x08C0))
            SP, OBJ = 0x20020000, 0x20100000
            mu.mem_write(SP + 0x20, struct.pack("<I", aspect_val))
            mu.mem_write(SP + 0x40, struct.pack("<HHHH", 0, 0, 1920, 1080))
            def hook_dsq(uc, addr, _sz, _):
                if addr == 0x625856:
                    uc.reg_write(R32.UC_ARM_REG_R0, is_dsq)
                    uc.reg_write(R32.UC_ARM_REG_PC, uc.reg_read(R32.UC_ARM_REG_LR))
            mu.hook_add(UC_HOOK_CODE, hook_dsq, begin=0x625856, end=0x625858)
            mu.reg_write(R32.UC_ARM_REG_SP, SP)
            mu.reg_write(R32.UC_ARM_REG_R4, OBJ)
            mu.emu_start(0x61033C | 1, 0x61035C)
            return struct.unpack("<HHHH", mu.mem_read(SP + 0x40, 8))

        self.assertEqual(call_h2_chunk17(patched, 2, is_dsq=0), (150, 0, 1620, 1080))
        self.assertEqual(call_h2_chunk17(patched, 1, is_dsq=0), (0, 0, 1920, 1080))
        self.assertEqual(call_h2_chunk17(patched, 2, is_dsq=1), (0, 0, 1920, 1080))


if __name__ == "__main__":
    unittest.main()
