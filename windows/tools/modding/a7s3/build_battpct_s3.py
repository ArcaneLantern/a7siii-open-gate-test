#!/usr/bin/env python3
"""Generate battpct_s3_v1 design JSON and PB_H C header for A7S III 5.01.

Unlocks battery percentage display and skips repeated non-InfoLITHIUM caution
popups (#0x462) for third-party / unauthenticated batteries by patching the 12
local NG-dependent percentage suppression checks and 4 accepted-caution reads
in appFw.so PT_LOAD[0] (volatile RAM only, offline-emulated only).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
DESIGN_OUT = ROOT / "windows/tools/modding/designs/battpct_s3_v1.json"
HEADER_OUT = ROOT / "windows/tools/camera_tests/CT6_memory_read_check/helper/expected_pb_battpct_s3_v1.h"

APPFW_SHA256 = "eba89299273542e9de89d64f3bd380114b2b9df67a246a6927cd7a83f2043781"

# 16 sites in appFw.so PT_LOAD[0] (file offset == virtual address):
# - 12 percentage display sites (translator_battery_using, translator_battery_sub,
#   translator_battery_total_amount): force NG flag read -> mov wN, #0
# - 4 accepted-caution #0x462 read sites (after bl #0x28a53e8): force -> mov wN, #1
PATCHES = [
    ("PCT-using-1", 0x023D8EE4, "75804639", "15008052", "translator_battery_using::translate", "percentage_display: ldrb w21, [x3, #0x1a0] -> mov w21, #0"),
    ("PCT-using-2", 0x023D8F74, "95224139", "15008052", "translator_battery_using::translate", "percentage_display: ldrb w21, [x20, #0x48] -> mov w21, #0"),
    ("PCT-sub-1", 0x023D9134, "75804639", "15008052", "translator_battery_sub::translate", "percentage_display: ldrb w21, [x3, #0x1a0] -> mov w21, #0"),
    ("PCT-sub-2", 0x023D91A0, "75204139", "15008052", "translator_battery_sub::translate", "percentage_display: ldrb w21, [x3, #0x48] -> mov w21, #0"),
    ("PCT-tot-1", 0x023D9404, "80224139", "00008052", "translator_battery_total_amount::translate", "percentage_display: ldrb w0, [x20, #0x48] -> mov w0, #0"),
    ("PCT-tot-2", 0x023D940C, "80c24239", "00008052", "translator_battery_total_amount::translate", "percentage_display: ldrb w0, [x20, #0xb0] -> mov w0, #0"),
    ("PCT-tot-3", 0x023D9428, "80224139", "00008052", "translator_battery_total_amount::translate", "percentage_display: ldrb w0, [x20, #0x48] -> mov w0, #0"),
    ("PCT-tot-4", 0x023D9430, "81c24239", "01008052", "translator_battery_total_amount::translate", "percentage_display: ldrb w1, [x20, #0xb0] -> mov w1, #0"),
    ("PCT-tot-5", 0x023D948C, "80224139", "00008052", "translator_battery_total_amount::translate", "percentage_display: ldrb w0, [x20, #0x48] -> mov w0, #0"),
    ("PCT-tot-6", 0x023D94F0, "80224139", "00008052", "translator_battery_total_amount::translate", "percentage_display: ldrb w0, [x20, #0x48] -> mov w0, #0"),
    ("PCT-tot-7", 0x023D95EC, "80224139", "00008052", "translator_battery_total_amount::translate", "percentage_display: ldrb w0, [x20, #0x48] -> mov w0, #0"),
    ("PCT-tot-8", 0x023D95FC, "80c24239", "00008052", "translator_battery_total_amount::translate", "percentage_display: ldrb w0, [x20, #0xb0] -> mov w0, #0"),
    ("CTN-using", 0x01B6D288, "00004039", "20008052", "0x1b6d25c", "using battery caution: ldrb w0, [x0] -> mov w0, #1"),
    ("CTN-sub", 0x01B6D2FC, "00004039", "20008052", "0x1b6d2d0", "secondary battery caution: ldrb w0, [x0] -> mov w0, #1"),
    ("CTN-start-A", 0x020C75D8, "1c004039", "3c008052", "0x20c75bc", "startup caution path A: ldrb w28, [x0] -> mov w28, #1"),
    ("CTN-start-B", 0x020C7A94, "1b004039", "3b008052", "0x20c7a78", "startup caution path B: ldrb w27, [x0] -> mov w27, #1"),
]

# Verification guards in appFw.so PT_LOAD[0] (strictly non-overlapping with PATCHES):
GUARDS = [
    (0x0000000, 16, bytes.fromhex("7f454c46020101030000000000000000"), "ELF64 header magic"),
    (0x1B6D264, 16, bytes.fromhex("f35301a9b3830091f40300aae00313aa"), "using battery caution pre-site guard"),
    (0x1B6D2D8, 16, bytes.fromhex("f35301a9b3830091f40300aae00313aa"), "secondary battery caution pre-site guard"),
    (0x20C75B8, 16, bytes.fromhex("e0031baab8c3369410d31f941c004039"), "startup caution path A pre-site guard"),
    (0x20C7A78, 16, bytes.fromhex("89c23694e1d11f941b0040391b010034"), "startup caution path B pre-site guard"),
    (0x23D8EC8, 16, bytes.fromhex("1f0400713f3c00b9f40303aae1040054"), "translator_battery_using pre-site guard"),
    (0x23D93F0, 16, bytes.fromhex("816a40b90000010b604a00b980008052"), "translator_battery_total_amount pre-site guard"),
]


def verify_layout_and_binary(appfw_path: Path | None) -> None:
    for go, gl, _, note in GUARDS:
        for pid, off, *_ in PATCHES:
            if go < off + 4 and off < go + gl:
                raise SystemExit(f"Guard 0x{go:x} ({note}) overlaps patch {pid} 0x{off:x}")
    if appfw_path is None:
        return
    raw = appfw_path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if sha != APPFW_SHA256:
        raise SystemExit(f"appFw.so SHA-256 mismatch: got {sha}, expected {APPFW_SHA256}")
    for off, length, expected, note in GUARDS:
        actual = raw[off:off + length]
        if actual != expected:
            raise SystemExit(f"Guard mismatch at 0x{off:x} ({note}): got {actual.hex()}, expected {expected.hex()}")
    for pid, off, old_h, _, _, _ in PATCHES:
        old_b = bytes.fromhex(old_h)
        actual = raw[off:off + len(old_b)]
        if actual != old_b:
            raise SystemExit(f"Site mismatch at 0x{off:x} ({pid}): got {actual.hex()}, expected {old_h}")


def fmt_c_bytes(data: bytes) -> str:
    padded = list(data) + [0] * (16 - len(data))
    return "{ " + ", ".join(f"0x{b:02x}" for b in padded) + " }"


def write_outputs() -> None:
    design = {
        "schema_version": 1,
        "design": "battpct_s3_v1",
        "build": "a7s3_501",
        "camera": "A7S III (ILCE-7SM3), firmware 5.01",
        "title": "Non-InfoLITHIUM battery percentage and caution bypass (volatile RAM)",
        "status": "offline-emulated only, not yet tested on physical hardware",
        "scope": "Local NG-dependent percentage suppression and four accepted-caution #0x462 reads only. No authentication, charging, temperature or shutdown patch.",
        "target_library": "appFw.so",
        "persistent_writes": False,
        "artifact_sha256": {
            "appFw.so": APPFW_SHA256,
        },
        "patches": [
            {
                "id": pid,
                "binary": "appFw.so",
                "kind": "code",
                "function": fn,
                "file_off": f"0x{off:x}",
                "va": f"0x{off:x}",
                "length": 4,
                "old": old_h,
                "new": new_h,
                "note": note,
            }
            for pid, off, old_h, new_h, fn, note in PATCHES
        ],
        "guards": [
            {
                "binary": "appFw.so",
                "file_off": f"0x{off:x}",
                "va": f"0x{off:x}",
                "length": length,
                "bytes": expected.hex(),
                "note": note,
            }
            for off, length, expected, note in GUARDS
        ],
    }
    DESIGN_OUT.parent.mkdir(parents=True, exist_ok=True)
    DESIGN_OUT.write_text(json.dumps(design, indent=1) + "\n", encoding="utf8")

    s0_entries = [
        f'    {{ 0x{off:x}, {length}, 0, {fmt_c_bytes(expected)}, {fmt_c_bytes(b"")} }}, /* {note} */'
        for off, length, expected, note in GUARDS
    ]
    for pid, off, old_h, new_h, _, _ in PATCHES:
        old_b = bytes.fromhex(old_h)
        new_b = bytes.fromhex(new_h)
        s0_entries.append(
            f'    {{ 0x{off:x}, {len(old_b)}, 1, {fmt_c_bytes(old_b)}, {fmt_c_bytes(new_b)} }}, /* {pid} */'
        )

    header = "\n".join([
        "/* Generated by windows/tools/modding/a7s3/build_battpct_s3.py. Do not edit. */",
        f"/* appFw.so {APPFW_SHA256[:16]}... (A7S III, firmware 5.01). */",
        '#define PB_DESIGN "battpct_s3_v1"',
        '#define PB_LIB "appFw.so"',
        f"#define PB_N_S0 {len(s0_entries)}",
        "#define PB_N_DS 0",
        "#define PB_N_PTR 0",
        "#define PB_N_TREE 0",
        "#define PB_BLOCK_BYTES 0",
        "#define PB_MAX 32",
        "static const struct pb_site pb_s0[PB_N_S0] = {",
        *s0_entries,
        "};",
        "static const struct pb_site pb_ds[1] = { { 0 } };",
        "static const u32 pb_ds_foff[1] = { 0 };",
        "static const struct pb_ptr pb_ptr[1] = { { 0 } };",
        "static const struct pb_treev pb_trees[1] = { { 0 } };",
        "static const u8 pb_block[1] = { 0 };",
        "",
    ])
    HEADER_OUT.write_text(header, encoding="utf8")


def main() -> int:
    ap = argparse.ArgumentParser(description="Build battpct_s3_v1 design JSON and PB_H header.")
    ap.add_argument("--appfw", type=Path, default=None, help="Optional unpacked A7S III 5.01 appFw.so path for byte verification")
    args = ap.parse_args()

    appfw_path = args.appfw or (Path(os.environ["A7S3_APPFW"]) if os.environ.get("A7S3_APPFW") else None)
    verify_layout_and_binary(appfw_path)
    write_outputs()
    print(f"Wrote {DESIGN_OUT.relative_to(ROOT)} and {HEADER_OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
