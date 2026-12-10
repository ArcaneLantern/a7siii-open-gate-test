"""Build and emulate ogfilesih2560_s3_v1 (HEVC All-Intra XAVC S-I 4K at 3840x2560 for A7S III 5.01):
  libJit_s3_Q19.so  readcheck.c level 19: apply (44 data sites, 0 code sites)
  libJit_s3_Q20.so  readcheck.c level 20: put back (bit-exact restore)

Ported from the hardware-proven ZV-E1 ogfilesih2560_zv_v1 (PR #36) and A7 IV / A7C II ogfilesih2560p1 design:
  - libmpr.so (2 data sites, 10 bytes):
      1. 0x2d44e0 (8 B): g_videoParamComb row 9 (XAVC S-I 4K) codec 0 (AVC) -> 1 (HEVC), 3840x2160 -> 3840x2560
      2. 0x2dc738 (2 B): MP4 track halfword jump table (0x2dc728) row 9 entry 0x0076 -> 0x006c (routes to row 7's
         hvc1 4:2:2 10-bit case, using HEVC size immediate at 0x223d10 which L19 sets to 3840x2560)
  - av-cam.bin (42 data sites, 291 bytes):
      - 6 XAVC S-I 4K movie descriptors (#112..#117, keys 105204..105209, 29.97p / 25p / 23.98p):
        format 0x18 -> 0x0e (HEVC_MP4), profile key -> dormant 5760x3240 HEVC 4:2:2 10-bit profile
        (100900 for 29.97p, 100901 for 25p, 101000 for 23.98p), f24/f30 0 -> 1, CreateCh +0x3c 8/7 -> 6,
        EncCdMode 0 -> 1, raster 3840x2160 -> 3840x2560, CodecType 1 -> 2 (HEVC), PredMode 0 -> 1.
      - 3 dormant 5760x3240 HEVC 4:2:2 10-bit profiles (100900 @ 0x3c2df8 29.97p, 100901 @ 0x3c2ff8 25p,
        101000 @ 0x3c30f8 23.98p): raster -> 3840x2560 (+0x04, +0x34, +0x8a), +0x4c 8640 -> 5760 (1.5x width),
        +0x56 1632 -> 1280 (half height in 32-row CTUs), MParam 3 -> 1, NParam/NdParam 30/24 -> 1/1 (I pictures only).

Stacks cleanly on top of L19 (ogfile2560_hs_s_s3_v2).
Offline-emulated only; NOT YET RUN ON PHYSICAL A7S III HARDWARE.

Usage:
  A7S3_FW_DIR=/path/to/0700_part_image/dev python build_sihevc.py [--verify-only]
"""
import argparse
import hashlib
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_INTR
from unicorn import arm64_const as A

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
CT6 = REPO / "windows/tools/camera_tests/CT6_memory_read_check"
HELPER = CT6 / "helper"
HELPER_S3 = CT6 / "helper_s3"
DESIGNS = REPO / "windows/tools/modding/designs"

DESIGN = "ogfilesih2560_s3_v1"
LIBMPR_SHA256 = "59ea134f5a40166379258126b7ff02c0b36b9846129b22b4cdc7faa52c927459"
AVCAM_SHA256 = "27b7ab03f0b7a3ad93329e19a9d6c873cc3b22253edc7b18b2821dca3675666b"
LOAD0 = 0x2EAFA4
AVCAM_PHYS = 0x401000000

# A7S III 5.01 verified offsets
LM_COMB_ROW9 = 0x2D44E0
LM_TRACK_JT = 0x2DC728
LM_TRACK_ROW9 = LM_TRACK_JT + 8 * 2  # 0x2dc738 (case 9 = index 8, 2-byte signed entry)
LM_TRACK_FN = 0x223C4C
LM_TRACK_TAIL = 0x223D50

AV_CLIP = 0x38BBDC
AV_UNIT = 0x38D8C8
AV_DESC_BASE = 0x38D968
AV_DESC_STRIDE = 0x90

# Six XAVC S-I 4K movie descriptors (29.97p, 25p, 23.98p; excluding S&Q 105217..105219)
DESCRIPTORS = [
    {"desc_idx": 112, "off": 0x391868, "rate": "29.97p", "rate_code": 2, "qc": 12, "old_key": 105204, "new_key": 100900, "old_f3c": 8},
    {"desc_idx": 113, "off": 0x3918F8, "rate": "25p",    "rate_code": 3, "qc": 13, "old_key": 105205, "new_key": 100901, "old_f3c": 8},
    {"desc_idx": 114, "off": 0x391988, "rate": "23.98p", "rate_code": 5, "qc": 14, "old_key": 105206, "new_key": 101000, "old_f3c": 8},
    {"desc_idx": 115, "off": 0x391A18, "rate": "29.97p", "rate_code": 2, "qc": 15, "old_key": 105207, "new_key": 100900, "old_f3c": 7},
    {"desc_idx": 116, "off": 0x391AA8, "rate": "25p",    "rate_code": 3, "qc": 18, "old_key": 105208, "new_key": 100901, "old_f3c": 7},
    {"desc_idx": 117, "off": 0x391B38, "rate": "23.98p", "rate_code": 5, "qc": 19, "old_key": 105209, "new_key": 101000, "old_f3c": 7},
]

# Three dormant 5760x3240 HEVC 4:2:2 10-bit profiles in A7S III 5.01 av-cam.bin
PROFILES = [
    {"key": 100900, "off": 0x3C2DF8, "rate": "29.97p", "old_gop": "031e001e00"},
    {"key": 100901, "off": 0x3C2FF8, "rate": "25p",    "old_gop": "0318001800"},
    {"key": 101000, "off": 0x3C30F8, "rate": "23.98p", "old_gop": "0318001800"},
]

X = lambda n: getattr(A, f"UC_ARM64_REG_X{n}")


def hx(b: bytes) -> str:
    return ", ".join(f"0x{x:02x}" for x in b)


def find_fw_file(fw_dir: Path, rels):
    for rel in rels:
        p = fw_dir / rel
        if p.is_file():
            return p
    raise FileNotFoundError(f"Missing firmware file under {fw_dir}: {rels}")


def load_firmware(fw_dir: Path):
    lm_path = Path(os.environ["A7S3_LIBMPR"]) if os.environ.get("A7S3_LIBMPR") else find_fw_file(
        fw_dir, ("nflasha15_unpacked/lib/libmpr.so", "nflasha15/lib/libmpr.so", "libmpr.so"))
    av_path = Path(os.environ["A7S3_AVCAM"]) if os.environ.get("A7S3_AVCAM") else find_fw_file(
        fw_dir, ("nflasha3_unpacked/av-cam.bin", "nflasha3/av-cam.bin", "av-cam.bin"))
    lm = lm_path.read_bytes()
    av = av_path.read_bytes()
    assert hashlib.sha256(lm).hexdigest() == LIBMPR_SHA256, f"libmpr.so sha mismatch: {hashlib.sha256(lm).hexdigest()}"
    assert hashlib.sha256(av).hexdigest() == AVCAM_SHA256, f"av-cam.bin sha mismatch: {hashlib.sha256(av).hexdigest()}"
    return lm, av


def build_design(lm: bytes, av: bytes) -> dict:
    checked_2c = 0
    for off in range(0x3B00F8, 0x3D5000, 0x100):
        if off + 0x100 > len(av):
            break
        if struct.unpack_from("<I", av, off)[0] != 0x0E:
            continue
        w, h = struct.unpack_from("<HH", av, off + 0x04)
        w2, h2 = struct.unpack_from("<II", av, off + 0x34)
        f4c = struct.unpack_from("<H", av, off + 0x4C)[0]
        f56 = struct.unpack_from("<H", av, off + 0x56)[0]
        if w == w2 and h == h2 and w in (3840, 5760) and f56 != 0:
            assert f4c * 2 == w * 3, f"profile @ 0x{off:x}: +0x4c={f4c} != 1.5*{w}"
            assert f56 == ((h // 2 + 31) // 32) * 32, f"profile @ 0x{off:x}: +0x56={f56}"
            checked_2c += 1
    assert checked_2c == 63, f"expected 63 two-core HEVC profiles, found {checked_2c}"

    patches = []

    def add_patch(binary, kind, off, old_b, new_b, note):
        img = lm if binary == "libmpr.so" else av
        assert len(old_b) == len(new_b) <= 16 and old_b != new_b
        assert img[off:off + len(old_b)] == old_b, (
            f"{binary} 0x{off:x}: stock {img[off:off + len(old_b)].hex()} != expected {old_b.hex()}"
        )
        va = f"0x{off:x}" if binary == "libmpr.so" else f"0xffffffc001{off:06x}"
        patches.append({
            "binary": binary,
            "kind": kind,
            "file_off": f"0x{off:x}",
            "va": va,
            "old": old_b.hex(),
            "new": new_b.hex(),
            "note": note,
            "code": False,
        })

    # 1. libmpr.so: g_videoParamComb row 9 (XAVC S-I 4K)
    add_patch(
        "libmpr.so", "L1-comb", LM_COMB_ROW9,
        bytes.fromhex("00000000000f7008"),
        bytes.fromhex("01000000000f000a"),
        "g_videoParamComb row 9 (XAVC S-I 4K): codec 0 (AVC) -> 1 (HEVC) and 3840x2160 -> 3840x2560; intra/4:2:2/10-bit kept",
    )

    # 2. libmpr.so: MP4 track config 2-byte jump table row 9 -> row 7 (hvc1 4:2:2 10-bit)
    add_patch(
        "libmpr.so", "L5-track", LM_TRACK_ROW9,
        bytes.fromhex("7600"),
        bytes.fromhex("6c00"),
        "MP4 track config 0x223c4c jump table 0x2dc728 entry for row 9: 0x0076 (S-I avc1) -> 0x006c (row 7 hvc1 4:2:2 10-bit, using HEVC height immediate at 0x223d10)",
    )

    # 3. av-cam.bin: 6 XAVC S-I 4K movie descriptors (29.97p, 25p, 23.98p)
    for d in DESCRIPTORS:
        base = d["off"]
        assert base == AV_DESC_BASE + d["desc_idx"] * AV_DESC_STRIDE
        fmt, f04, rc, f0c, qc = struct.unpack_from("<5I", av, base)
        assert (fmt, f04, rc, f0c, qc) == (0x18, 0, d["rate_code"], 0, d["qc"])

        tag = f"descriptor #{d['desc_idx']} (XAVC S-I 4K, {d['rate']}, qc={d['qc']}, key {d['old_key']})"
        add_patch("av-cam.bin", "A1-desc", base + 0x00,
                  struct.pack("<I", 0x18), struct.pack("<I", 0x0E),
                  f"{tag}: format id +0x00 0x18 (XAVCS_MP4_I) -> 0x0e (HEVC_MP4)")
        add_patch("av-cam.bin", "A1-desc", base + 0x24,
                  struct.pack("<IIiI", 0, d["old_key"], -1, 0),
                  struct.pack("<IIiI", 1, d["new_key"], -1, 1),
                  f"{tag}: +0x24/+0x30 0 -> 1, profile key +0x28 {d['old_key']} -> {d['new_key']}")
        add_patch("av-cam.bin", "A1-desc", base + 0x3C,
                  struct.pack("<I", d["old_f3c"]), struct.pack("<I", 6),
                  f"{tag}: +0x3c (CreateCh +0x68) {d['old_f3c']} -> 6 (HEVC two-core landing)")
        add_patch("av-cam.bin", "A1-desc", base + 0x78,
                  bytes.fromhex("020000000000000f7008010201000004"),
                  bytes.fromhex("020001000000000f000a010202010004"),
                  f"{tag}: EncCdMode 0->1, raster 3840x2160->3840x2560, CodecType 1->2 (HEVC), PredMode 0->1")

    # 4. av-cam.bin: 3 dormant 5760x3240 HEVC 4:2:2 10-bit profiles (100900 29.97p, 100901 25p, 101000 23.98p)
    for p in PROFILES:
        base = p["off"]
        assert struct.unpack_from("<I", av, base + 0x20)[0] == p["key"]
        tag = f"profile key {p['key']} (dormant 5760x3240 HEVC 4:2:2 10-bit {p['rate']})"
        add_patch("av-cam.bin", "A2-profile", base + 0x04,
                  bytes.fromhex("8016a80c"), bytes.fromhex("000f000a"),
                  f"{tag}: raster +0x04 5760x3240 -> 3840x2560")
        add_patch("av-cam.bin", "A2-profile", base + 0x34,
                  bytes.fromhex("80160000a80c0000"), bytes.fromhex("000f0000000a0000"),
                  f"{tag}: raster +0x34 -> 3840x2560")
        add_patch("av-cam.bin", "A2-profile", base + 0x4C,
                  bytes.fromhex("c021"), bytes.fromhex("8016"),
                  f"{tag}: +0x4c 8640 -> 5760 (1.5x width)")
        add_patch("av-cam.bin", "A2-profile", base + 0x56,
                  bytes.fromhex("6006"), bytes.fromhex("0005"),
                  f"{tag}: +0x56 first-core rows 1632 -> 1280 (half of 2560 in 32-row CTUs)")
        add_patch("av-cam.bin", "A2-profile", base + 0x8A,
                  bytes.fromhex("8016a80c"), bytes.fromhex("000f000a"),
                  f"{tag}: raster +0x8a -> 3840x2560")
        add_patch("av-cam.bin", "A2-gop", base + 0x97,
                  bytes.fromhex(p["old_gop"]), bytes.fromhex("0101000100"),
                  f"{tag}: MParam 3->1, NParam/NdParam -> 1/1 (I pictures only)")

    # Verify strict non-overlap with ogfile2560_hs_s_s3_v1/v2
    for fname in ("ogfile2560_hs_s_s3_v1.json", "ogfile2560_hs_s_s3_v2.json"):
        other = json.loads((DESIGNS / fname).read_text(encoding="utf8"))
        for p in patches:
            p_lo = int(p["file_off"], 16)
            p_hi = p_lo + len(p["old"]) // 2
            for q in other["patches"]:
                if q["binary"] != p["binary"]:
                    continue
                q_lo = int(q["file_off"], 16)
                q_hi = q_lo + len(q["old"]) // 2
                assert p_hi <= q_lo or q_hi <= p_lo, f"overlap with {fname} at {p['binary']} 0x{p_lo:x}"

    lm_patches = [p for p in patches if p["binary"] == "libmpr.so"]
    av_patches = [p for p in patches if p["binary"] == "av-cam.bin"]
    assert len(lm_patches) == 2 and len(av_patches) == 42

    return {
        "build": "a7s3_501",
        "camera": "A7S III (ILCE-7SM3), firmware 5.01",
        "design": DESIGN,
        "title": "XAVC S-I 4K recorded as HEVC 4:2:2 10-bit I-only (PredMode 1, M=1, N=1) at 3840x2560",
        "generated_by": "contrib/a7siii/sihevc/build_sihevc.py",
        "family": "si-hevc",
        "format": "XAVC S-I 4K in the menu, recorded as HEVC 4:2:2 10-bit, I pictures only",
        "raster": [3840, 2560],
        "rates": ["23.98p", "25p", "29.97p"],
        "apply_after": "ogfile2560_hs_s_s3_v2 (L19)",
        "artifact_sha256": {"libmpr.so": LIBMPR_SHA256, "av-cam.bin": AVCAM_SHA256},
        "summary": {
            "libmpr.so": {"sites": len(lm_patches), "bytes": sum(len(p["old"]) // 2 for p in lm_patches), "code_sites": 0},
            "av-cam.bin": {"sites": len(av_patches), "bytes": sum(len(p["old"]) // 2 for p in av_patches), "code_sites": 0},
        },
        "two_core_hevc_profiles_checked": checked_2c,
        "descriptors": DESCRIPTORS,
        "profiles": PROFILES,
        "patches": patches,
        "status": "offline-emulated in Unicorn ARM64 from A7S III 5.01 firmware; NOT YET RUN ON PHYSICAL A7S III HARDWARE (port of hardware-proven ZV-E1 PR #36)",
    }


def write_header(design: dict, lm: bytes, av: bytes, out_path: Path):
    av_sites = []
    lm_sites = []
    for p in design["patches"]:
        off = int(p["file_off"], 16)
        old, new = bytes.fromhex(p["old"]), bytes.fromhex(p["new"])
        (av_sites if p["binary"] == "av-cam.bin" else lm_sites).append((off, 1, old, new))

    av_guards = [
        (AV_CLIP + 0x50, av[AV_CLIP + 0x50:AV_CLIP + 0x60]),
        (AV_UNIT + 0x20, av[AV_UNIT + 0x20:AV_UNIT + 0x30]),
    ]
    assert struct.unpack("<4I", av_guards[0][1]) == (1, 3840, 2160, 23)
    assert struct.unpack("<4I", av_guards[1][1]) == (0x486, 0x474, 0x477, 0x47A)
    for d in DESCRIPTORS:
        g_off = d["off"] + 0x08
        av_guards.append((g_off, av[g_off:g_off + 16]))
    for p in PROFILES:
        g_off = p["off"] + 0x20
        av_guards.append((g_off, av[g_off:g_off + 8]))

    lm_guards = [
        (0, lm[:16]),
        (LM_COMB_ROW9 + 8, lm[LM_COMB_ROW9 + 8:LM_COMB_ROW9 + 24]),
        (LM_COMB_ROW9 + 24, lm[LM_COMB_ROW9 + 24:LM_COMB_ROW9 + 32]),
        (LM_TRACK_JT, lm[LM_TRACK_JT:LM_TRACK_JT + 16]),
        (LM_TRACK_ROW9 + 2, lm[LM_TRACK_ROW9 + 2:LM_TRACK_ROW9 + 12]),
    ]

    tabs = {}
    for name, sites, guards in (("av", av_sites, av_guards), ("lm", lm_sites, lm_guards)):
        for ga, gb in guards:
            for sa, _, so, _ in sites:
                assert ga + len(gb) <= sa or sa + len(so) <= ga, f"{name} guard 0x{ga:x} overlaps site 0x{sa:x}"
        merged = sorted(sites + [(ga, 0, gb, b"") for ga, gb in guards])
        for k in range(len(merged) - 1):
            assert merged[k][0] + len(merged[k][2]) <= merged[k + 1][0], f"{name} entries overlap"
        tabs[name] = merged

    first = tabs["av"][0][0] & ~0xFFF
    last = max(a + len(o) for a, _, o, _ in tabs["av"])
    span = ((last - first) + 0xFFF) & ~0xFFF
    assert max(a + len(o) for a, _, o, _ in tabs["lm"]) <= LOAD0

    h16 = lambda b: hx(b.ljust(16, b"\0"))
    lines = [
        f"/* Generated by contrib/a7siii/sihevc/build_sihevc.py from {DESIGN}.json (A7S III 5.01). Do not edit. */",
        f"/* av-cam.bin {AVCAM_SHA256[:16]}..., libmpr.so {LIBMPR_SHA256[:16]}...; kind 1: site, kind 0: guard. */",
        f'#define MP_DESIGN "{DESIGN}"',
        f"#define MP_AV_FIRST 0x{first:x}UL",
        f"#define MP_AV_BYTES 0x{span:x}UL",
        "struct mp_site { u32 off; u8 len; u8 kind; u8 stock[16]; u8 changed[16]; };",
    ]
    for var, key in (("mp_av", "av"), ("mp_lm", "lm")):
        lines.append(f"static const struct mp_site {var}[] = {{")
        for off, kind, old, new in tabs[key]:
            lines.append(f"    {{ 0x{off:x}, {len(old)}, {kind}, {{ {h16(old)} }}, {{ {h16(new)} }} }},")
        lines.append("};")
    out_path.write_bytes(("\n".join(lines) + "\n").encode("utf8"))
    return first, span, tabs


def compile_libs(hdr_name: str):
    cc = [
        sys.executable, "-m", "ziglang", "cc",
        "-target", "aarch64-linux-gnu", "-std=gnu11", "-O1",
        "-Wall", "-Wextra", "-Werror", "-fPIC", "-shared",
        "-nostdlib", "-ffreestanding", "-fno-stack-protector", "-fno-builtin",
        "-fno-asynchronous-unwind-tables", "-Wl,-soname,libJit.so",
        "-Wl,--no-undefined", "-Wl,-z,now", "-g0", "-s", "-Wl,-z,max-page-size=4096",
    ]
    built = {}
    for level, step in ((19, "Q19"), (20, "Q20")):
        out = HELPER_S3 / f"libJit_s3_{step}.so"
        cmd = cc + [
            f"-DLEVEL={level}",
            f'-DMP_H="{hdr_name}"',
            f"-DAVCAM_PHYS=0x{AVCAM_PHYS:x}UL",
            "readcheck.c", "-o", str(out),
        ]
        subprocess.run(cmd, cwd=HELPER, check=True)
        raw = out.read_bytes()
        assert len(raw) <= 65520, f"{out.name} too large: {len(raw)}"
        built[step] = (out, hashlib.sha256(raw).hexdigest(), len(raw))
    return built


def apply_design_bytes(design: dict, lm: bytes, av: bytes):
    lm_b, av_b = bytearray(lm), bytearray(av)
    for p in design["patches"]:
        off = int(p["file_off"], 16)
        new = bytes.fromhex(p["new"])
        if p["binary"] == "libmpr.so":
            lm_b[off:off + len(new)] = new
        else:
            av_b[off:off + len(new)] = new
    return bytes(lm_b), bytes(av_b)


def emu_track_switch(lm_img: bytes, row_1based: int):
    """Run libmpr.so MP4 track config switch (0x223c4c) for row 1..14 up to the common tail at 0x223d50."""
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    msz = (LOAD0 + 0xFFF) & ~0xFFF
    mu.mem_map(0, msz)
    mu.mem_write(0, lm_img[:LOAD0])
    mu.mem_map(0x500000, 0x10000)
    out_buf = 0x501000
    in_buf = 0x502000
    mu.mem_write(out_buf, bytes(0x100))
    mu.mem_write(in_buf, bytes(0x100))
    mu.mem_write(in_buf + 0x0C, struct.pack("<III", row_1based, 0x1234, 2))
    mu.reg_write(X(0), out_buf)
    mu.reg_write(X(1), in_buf)
    mu.reg_write(A.UC_ARM64_REG_SP, 0x50F000)
    mu.emu_start(LM_TRACK_FN, LM_TRACK_TAIL, count=80)
    assert mu.reg_read(A.UC_ARM64_REG_PC) == LM_TRACK_TAIL
    fourcc = bytes(mu.mem_read(out_buf + 0x24, 4))[::-1].decode("ascii", "replace")
    chroma, depth = struct.unpack("<II", mu.mem_read(out_buf + 0x30, 8))
    h, w = struct.unpack("<HH", mu.mem_read(out_buf + 0x40, 4))
    return {"fourcc": fourcc, "w": w, "h": h, "chroma": chroma, "depth": depth}


def verify_firmware_logic(design: dict, lm: bytes, av: bytes, log: list):
    l19 = json.loads((DESIGNS / "ogfile2560_hs_s_s3_v2.json").read_text(encoding="utf8"))
    lm_l19 = bytearray(lm)
    for p in l19["patches"]:
        if p["binary"] == "libmpr.so":
            o = int(p["file_off"], 16)
            n = bytes.fromhex(p["new"])
            lm_l19[o:o + len(n)] = n
    lm_l19 = bytes(lm_l19)
    lm_both, av_both = apply_design_bytes(design, lm_l19, av)

    stock_r9 = emu_track_switch(lm, 9)
    l19_r9 = emu_track_switch(lm_l19, 9)
    both_r9 = emu_track_switch(lm_both, 9)
    both_r7 = emu_track_switch(lm_both, 7)
    assert stock_r9 == {"fourcc": "avc1", "w": 3840, "h": 2160, "chroma": 2, "depth": 10}, stock_r9
    assert l19_r9 == {"fourcc": "avc1", "w": 3840, "h": 2560, "chroma": 2, "depth": 10}, l19_r9
    assert both_r9 == both_r7 == {"fourcc": "hvc1", "w": 3840, "h": 2560, "chroma": 2, "depth": 10}, both_r9

    for row in range(1, 15):
        if row == 9:
            continue
        assert emu_track_switch(lm_both, row) == emu_track_switch(lm_l19, row), f"row {row} changed!"

    codec, w, h, intra, chroma, depth = struct.unpack_from("<IHHIII", lm_both, LM_COMB_ROW9)
    assert (codec, w, h, intra, chroma, depth) == (1, 3840, 2560, 1, 1, 1), (codec, w, h, intra, chroma, depth)
    log.append("PASS A1 libmpr track switch 0x223c4c: row 9 avc1 3840x2160 -> hvc1 4:2:2 10-bit 3840x2560; rows 1..8,10..14 unchanged")
    log.append("PASS A2 g_videoParamComb row 9: codec=1 (HEVC), 3840x2560, intra=1, chroma=4:2:2, depth=10-bit")

    for d in DESCRIPTORS:
        b = d["off"]
        assert struct.unpack_from("<I", av_both, b)[0] == 0x0E
        f24, key, neg1, f30 = struct.unpack_from("<IIiI", av_both, b + 0x24)
        assert (f24, key, neg1, f30) == (1, d["new_key"], -1, 1)
        assert struct.unpack_from("<I", av_both, b + 0x3C)[0] == 6
        ucore, enc_cd, _, w, h, _, _, ctype, pred = struct.unpack_from("<HHHHHBBBB", av_both, b + 0x78)
        assert (ucore, enc_cd, w, h, ctype, pred) == (2, 1, 3840, 2560, 2, 1)
    for p in PROFILES:
        b = p["off"]
        assert struct.unpack_from("<HH", av_both, b + 0x04) == (3840, 2560)
        assert struct.unpack_from("<II", av_both, b + 0x34) == (3840, 2560)
        assert struct.unpack_from("<H", av_both, b + 0x4C)[0] == 5760
        assert struct.unpack_from("<H", av_both, b + 0x56)[0] == 1280
        assert struct.unpack_from("<HH", av_both, b + 0x8A) == (3840, 2560)
        assert struct.unpack_from("<BHH", av_both, b + 0x97) == (1, 1, 1)
    log.append("PASS A3 av-cam.bin: 6 S-I descriptors (105204..105209, 29.97p/25p/23.98p) -> HEVC_MP4 2-core landing + 3 dormant profiles (100900/100901/101000) -> 3840x2560 I-only (M=1,N=1,Nd=1)")


def run_so(so_path: Path, lm_mem: bytes, av_mem: bytes, fail_lm_write=None, av_read_override=None):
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
        assert t != 1, "unexpected DT_NEEDED"
        tags[t] = v
    va2off = lambda va: next(p[2] + va - p[3] for p in ph if p[0] == 1 and p[3] <= va < p[3] + p[5])
    for t, s in ((7, 8), (23, 2)):
        for o in range(va2off(tags[t]), va2off(tags[t]) + tags[s], 24) if t in tags else ():
            where, info, add = struct.unpack_from("<QQq", elf, o)
            assert info & 0xFFFFFFFF == 1027
            mu.mem_write(SO + where, struct.pack("<Q", SO + add))
    ctor = struct.unpack("<Q", mu.mem_read(SO + tags[25], 8))[0]

    st = {"out": bytearray(), "lm_writes": [], "files": {}, "next": 10, "av": None, "pread_hits": 0}
    maps = f"7f00000000-{LIB + lib_map_sz:x} r-xp 00000000 fd:00 42 /usr/lib/libmpr.so\n".encode()

    def cstr(va):
        out = bytearray()
        while (c := mu.mem_read(va + len(out), 1)[0]):
            out.append(c)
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
            assert st["files"][a[0]][0] == "/dev/mem"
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
            assert st["files"][a[0]][0] == "/proc/self/mem" and LIB <= a[3] and a[3] + a[2] <= LIB + LOAD0
            st["lm_writes"].append(a[3] - LIB)
            if len(st["lm_writes"]) == fail_lm_write:
                ret = -5
            else:
                uc.mem_write(a[3], bytes(uc.mem_read(a[1], a[2])))
                ret = a[2]
        elif nr == 222:
            assert st["files"][a[4]][0] == "/dev/mem"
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
    lm_after = bytes(mu.mem_read(LIB, LOAD0)) + lm_mem[LOAD0:]
    return st["out"].decode(), lm_after, bytes(av_buf), st["lm_writes"]


def verify_so_emulation(design: dict, lm: bytes, av: bytes, log: list):
    q19 = HELPER_S3 / "libJit_s3_Q19.so"
    q20 = HELPER_S3 / "libJit_s3_Q20.so"

    l19 = json.loads((DESIGNS / "ogfile2560_hs_s_s3_v2.json").read_text(encoding="utf8"))
    lm_l19, av_l19 = bytearray(lm), bytearray(av)
    for p in l19["patches"]:
        o, n = int(p["file_off"], 16), bytes.fromhex(p["new"])
        (lm_l19 if p["binary"] == "libmpr.so" else av_l19)[o:o + len(n)] = n
    lm_l19, av_l19 = bytes(lm_l19), bytes(av_l19)

    for label, base_lm, base_av in (("stock", lm, av), ("with L19 applied", lm_l19, av_l19)):
        exp_lm, exp_av = apply_design_bytes(design, base_lm, base_av)
        rep, lm1, av1, w = run_so(q19, base_lm, base_av)
        assert rep.startswith("readcheck 1 level 19\n") and "DONE: every site holds the target bytes (apply)" in rep, rep
        assert lm1 == exp_lm and av1 == exp_av and len(w) == 2, (label, len(w))

        rep, lm2, av2, w = run_so(q19, lm1, av1)
        assert "NOTHING TO DO" in rep and lm2 == lm1 and av2 == av1 and not w, rep

        rep, lm3, av3, w = run_so(q20, lm1, av1)
        assert rep.startswith("readcheck 1 level 20\n") and "DONE: every site holds the target bytes (put back)" in rep, rep
        assert lm3 == base_lm and av3 == base_av and len(w) == 2, label

        rep, lm4, av4, w = run_so(q20, lm3, av3)
        assert "NOTHING TO DO" in rep and lm4 == base_lm and av4 == base_av and not w, rep
        log.append(f"PASS B1 ({label}): Q19 apply (44 sites), Q19 re-apply no-op, Q20 putback bit-exact, Q20 re-putback no-op")

    for what, is_av, at in (
        ("libmpr ELF guard", False, 0x04),
        ("libmpr comb guard", False, LM_COMB_ROW9 + 8),
        ("libmpr track site", False, LM_TRACK_ROW9),
        ("av-cam UNIT guard", True, AV_UNIT + 0x20),
        ("av-cam CLIP guard", True, AV_CLIP + 0x50),
        ("av-cam desc 105204 site", True, 0x391868 + 0x80),
        ("av-cam profile 100900 key guard", True, 0x3C2DF8 + 0x20),
        ("av-cam profile 101000 site", True, 0x3C30F8 + 0x97),
    ):
        blm, bav = bytearray(lm), bytearray(av)
        (bav if is_av else blm)[at] ^= 1
        rep, lm_after, av_after, w = run_so(q19, bytes(blm), bytes(bav))
        assert "nothing is written" in rep and lm_after == bytes(blm) and av_after == bytes(bav) and not w, (what, rep)
    log.append("PASS B2 refusals: 8 corrupted guard/site cases refused with 0 writes")

    exp_lm, exp_av = apply_design_bytes(design, lm, av)
    for tag, so, blm, bav in (("apply", q19, lm, av), ("putback", q20, exp_lm, exp_av)):
        for n in (1, 2):
            rep, lm_after, av_after, _ = run_so(so, blm, bav, fail_lm_write=n)
            assert "NOT DONE: a step failed" in rep and lm_after == blm and av_after == bav, (tag, n, rep)
    log.append("PASS B3 rollback: libmpr pwrite failure at step 1 and 2 rolls back BOTH libmpr.so and av-cam.bin bit-exact (apply & putback)")

    rep, lm_after, av_after, w = run_so(q19, lm, av, av_read_override=(0x391868, 1))
    assert "differs from the mapping; nothing is written" in rep and lm_after == lm and av_after == av and not w, rep
    rep, lm_after, av_after, w = run_so(q19, lm, av, av_read_override=(0x391868, 2))
    assert "NOT DONE: a step failed" in rep and lm_after == lm and av_after == av and not w, rep
    log.append("PASS B4 av-cam pread64 checks: pass-1 mismatch refused (0 writes) + post-write readback mismatch rolled back bit-exact")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify-only", action="store_true")
    ap.add_argument("--fw-dir", type=Path, default=Path(os.environ.get("A7S3_FW_DIR") or (REPO / "work/extracted/a7s3_501/0700_part_image/dev")))
    args = ap.parse_args()

    lm, av = load_firmware(args.fw_dir)
    design = build_design(lm, av)
    json_path = DESIGNS / f"{DESIGN}.json"
    local_json = HERE / f"{DESIGN}.json"
    hdr_name = f"expected_mp_{DESIGN}.h"
    hdr_path = HELPER / hdr_name
    local_hdr = HERE / hdr_name

    if not args.verify_only:
        text = json.dumps(design, indent=2) + "\n"
        json_path.write_bytes(text.encode("utf8"))
        local_json.write_bytes(text.encode("utf8"))
        first, span, _ = write_header(design, lm, av, hdr_path)
        local_hdr.write_bytes(hdr_path.read_bytes())
        built = compile_libs(hdr_name)
        for step, (path, sha, sz) in built.items():
            print(f"BUILT {path.name}: {sz} bytes, sha256={sha}")
        print(f"MP_AV_FIRST=0x{first:x}, MP_AV_BYTES=0x{span:x}")
    else:
        assert json_path.exists() and hdr_path.exists()

    log = [f"=== Emulation of {DESIGN} (libJit_s3_Q19.so / libJit_s3_Q20.so) ==="]
    verify_firmware_logic(design, lm, av, log)
    verify_so_emulation(design, lm, av, log)
    log.append("ALL PASS")
    out_txt = "\n".join(log) + "\n"
    print(out_txt, end="")
    if not args.verify_only:
        (HERE / "emulation_result_sihevc.txt").write_bytes(out_txt.encode("utf8"))


if __name__ == "__main__":
    main()
