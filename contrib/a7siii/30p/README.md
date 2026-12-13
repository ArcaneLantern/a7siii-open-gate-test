<!-- SPDX-License-Identifier: GPL-3.0-only -->
<!-- Copyright (C) 2026 mlafx -->
<!-- Based on Arcane Lantern's work, https://github.com/ArcaneLantern (A7S III open gate test kit); see NOTICE. -->

# A7S III 5.01: open gate at 29.97p (30p, NTSC) — design notes and camera test

This contribution adds 29.97p to the two open-gate states of the kit. It is based on Arcane Lantern's work: the 24p designs
`ogsq_s3_v5` / `ogh2816_s3_v1` and the encoder designs `ogfile2560_hs_s_s3_v2` / `ogfile4224_s3_v1` are the templates, and every
library is built from the kit's own `helper/readcheck.c` with the kit's toolchain (zig 0.13.0 reproduces the pinned L5, L6, H5, H6,
L19, L20, K19, K20, R19 and R20 byte for byte).

| Form | State | New steps (apply / put back) | On a camera |
|---|---|---|---|
| `apply30` / `putback30` | 3840 x 2560 at 29.97p | P5 / P6 (sensor, drive mode 0x820), Q19 / Q20 (encoder) | **Ran** (XAVC S 4K 4:2:2 10-bit) |
| `apply4224_30` / `putback4224_30` | 4224 x 2816 at 29.97p | T5 / T6 (sensor, 0x820), F19 / F20 (encoder, on K19 or J19) | **Ran** (XAVC S 4K 4:2:2 10-bit) |
| `apply4224_30 --rate300` | the same at 300 Mbps | T5 / T6, W19 / W20 (on R19) | not run |

Not run on a camera: XAVC HS 4K at 29.97p, 300 Mbps at 29.97p, `--no-meta` at 29.97p, the 50 Hz (PAL 25p) records, and the put back
forms (the tester put back by a battery pull).

## What changes, in short

- **Sensor side (drive mode 0x820, index 10).** 4K 29.97p is drive mode 0x820 (in the 50 Hz system the same mode runs 25p). Its
  table rows are changed exactly as v5 changes 0x8c0's, at 0x820's own entries (tables and strides from the sensor object's
  constructor, 0x86d716 -> 0x86eb40). New: a timing row for the full-height sensor mode at 29.97p, **313 / 3828 / P29 / E23**
  (1,201,200 units of 1/36 MHz, the stock rules: P odd, P | VMAX, VMAX % 4 == 0, E/P = the fraction of the line length; HMAX 313 as
  v5), and the read-out row VMAX/4 - 23 = 934. The two picture records are shared by 0x8c0 and 0x820, so the 30p step only *requires*
  the 24p step's records (L5 / H5) and refuses otherwise.
- **Stored drive-parameter record.** Computed with the camera's own calculator (cpapp-b.bin 0x33625c, the sensor object's virtual
  method +0xc) run in Unicorn: it reproduces all 40 stock records of `s3_reference.json` and v5's 0x8c0 record (except +0x6/+0x7, the
  vertical sampling ratio the design sets). 0x820's record changes the same 62 offsets as v5's; +0x6/+0x7 are 16/19 (3840 state) or
  27/32 (4224 state). The camera's run-time bytes of this record (24, read in two dumps) do not overlap the changed offsets.
- **Encoder side.** av-cam.bin's descriptor lookup (0x21fc6c) is a first-match search; with frame-rate code 2 (29.97p) it answers 14
  descriptors for XAVC S 4K / XAVC HS 4K at 3840 wide. Q19 changes them and their profiles as v2 does at 23.98p/25p (48 sites); F19 as
  K19 does (98 sites: raster, both encoder cores, Level 6); W19 adds R19's 300 Mbps / Level 6.1 rule (113 sites). The lookup code run
  in Unicorn confirms that, with the steps applied, a 29.97p request hits exactly these descriptors and no other request changes.
- **Order.** Apply: the 24p state's steps, then the 30p steps. Put back: the 30p steps first (Q20/F20/W20, then P6/T6), then the 24p
  ones. If an apply stops before P5/T5, the base state's own put back (or a battery pull) is the way back; the stop text says so.

Rate independence was checked for N16 (DmmCfg layouts are chosen by size class), K16 (the size-table entry is shared; a 0x820 dump read
the 3840 x 2560 word), the second scaler, the comb rows and the MP4 header sites.

## Camera test (one ILCE-7SM3, firmware 5.01, NTSC, 2026-12-13, macOS)

Lens Sigma 35mm F1.2 DG DN Art, S-Log3 / S-Gamut3.Cine. Each state was applied after a 10-second battery pull, with the camera set
to the matching frame rate before the apply.

| Clip | Kit form | Codec (ffprobe) | Raster | Rate | Frames | Video bit rate |
|---|---|---|---|---|---|---|
| S1600 | `apply4224` | H.264 High, L6.0, 4:2:0 8-bit | 4224 x 2816 | 23.976 | 312 | 52.5 Mbit/s |
| S1601 | `apply4224` | HEVC Rext, L6.0, 4:2:2 10-bit | 4224 x 2816 | 23.976 | 216 | 47.1 Mbit/s |
| S1602 | `apply4224` | HEVC Rext, L6.0, 4:2:2 10-bit | 4224 x 2816 | 23.976 | 96 | 48.8 Mbit/s |
| **S1603** | **`apply4224_30`** | H.264 High 4:2:2, L6.0, 10-bit | **4224 x 2816** | **29.97** | 450 | 134.1 Mbit/s |
| **S1604** | **`apply30 --big6`** | H.264 High 4:2:2, L5.1, 10-bit | **3840 x 2560** | **29.97** | 105 | 145.0 Mbit/s |

- S1600–S1602 also confirm the **4224 x 2816 state at 23.98p with N16** on an A7S III (the earlier report in issue #8 was made
  with the kit of 2026-11-28, before N16).
- `apply4224_30`: read-only check `VERDICT READY (stock preflight)`, then N16, H5, K16, K19, S16, C19, T5, F19 all DONE in one
  session. The closing dump: last drive mode **0x820**, sensor register shadow on matrix column 1 (full height), second scaler block
  `[4240, 2816, 8, 0, 4224, 2816, 0, 0, 0, 0]` = 4224 x 2816 from (8, 0) at scale 1, EQUAL to the design.
- `apply30 --big6`: check READY, then L5, L16, L19, S16, C19, P5, Q19, G37 all DONE. Its closing dump did not run (the library was
  not sent), so there is no dump of this state.
- Frames taken from S1603 (at 1 s and 13 s) and S1604 (at 2 s) show the whole 3:2 picture with no band of wrong rows.
- Two earlier `apply4224_30` attempts stopped at the read-only check (`NOT READY`, nothing written) because the 23.98p 4224 state
  was still in memory; a battery pull fixed that.
- Sony's XML beside each clip still says 3840 x 2160, 16:9 (unchanged by the kit, as at 24p).

`media/` holds, per clip, the ffprobe stream data (`<clip>.json`) and Sony's XML (`<clip>M01.XML`) with the camera serial number
and the UMID replaced by `REDACTED`.

## Offline checks

`tests/test_30p_s3.py` (runs without a camera; the firmware-based parts need `A7S3_CPAPP_B` / `A7S3_FW_DIR` as the other tests).
The generators in `windows/tools/modding/s3/` rebuild every design JSON and header of this contribution from the 5.01 firmware files.
