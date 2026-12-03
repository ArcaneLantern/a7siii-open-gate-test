# HEVC All-Intra XAVC S-I 4K (`ogfilesih2560_s3_v1`, steps `Q19` / `Q20`)

Status: **Offline-emulated only in Unicorn ARM64 (8/8 PASS); NOT YET RUN ON PHYSICAL A7S III HARDWARE.**
Ported from the hardware-proven ZV-E1 `ogfilesih2560_zv_v1` design (ZV-E1 PR `#36`) and upstream A7 IV / A7C II `ogfilesih2560p1` design.

## What It Does
Turns the camera's **XAVC S-I 4K** menu format (at **23.98p**, **25p**, and **29.97p**) into **HEVC 4:2:2 10-bit All-Intra** (I-pictures only, `M=1, N=1, Nd=1`, `hvc1` MP4) at **3840 x 2560** using **44 data-only sites (0 code sites)**:
- `libmpr.so` (2 data sites, 10 bytes):
  - `0x2d44e0` (8 B): `g_videoParamComb` row 9 codec `0` (AVC) -> `1` (HEVC) and `3840x2160` -> `3840x2560`.
  - `0x2dc738` (2 B): MP4 track halfword jump table (`0x2dc728`) row 9 entry `0x0076` -> `0x006c` (routes to row 7 `hvc1` 4:2:2 10-bit, picking up the `3840x2560` height immediate at `0x223d10` patched by `L19`).
- `av-cam.bin` (42 data sites, 291 bytes):
  - Repoints the 6 XAVC S-I 4K movie descriptors (`#112..#117`, keys `105204..105209`: 29.97p, 25p, 23.98p) to Sony's 3 dormant `5760x3240` HEVC 4:2:2 10-bit profiles (`100900` 29.97p, `100901` 25p, `101000` 23.98p), rewritten to `3840x2560` two-core landing (`+0x4c = 5760`, `+0x56 = 1280`, `M=1, N=1, Nd=1`).

## Compatibility & Stacking
- **0 overlapping sites** with `ogfile2560_hs_s_s3_v1/v2` (`L19`/`N19`) or `hbr` (`G19`).
- Use with `3840x2560` open gate (`L19`):
  - Single session: `python windows/tools/camera_tests/CT6_memory_read_check/s3_apply.py apply --sihevc` (put back with `putback --sihevc`)
  - Or standalone after open gate is applied: `s3_apply.py sihevc` (`Q19`) / `s3_apply.py sihevc-putback` (`Q20`), or via `macos/sihevc_{apply,putback}.command` / `windows/sihevc_{apply,putback}.cmd`.
- Note: the stock A7S III sensor open-gate step `L5` covers `23.98p`; `25p` / `29.97p` XAVC S-I descriptors are included for full compatibility with PAL 25p / 29.97p sensor steps.
- RAM-only; put back or a 10-second battery pull returns the camera to stock.

## Verification
- **Offline Unicorn ARM64 emulation (8/8 PASS)** in `emulation_result_sihevc.txt` (reproducible with `A7S3_FW_DIR=/path/to/0700_part_image/dev python -I -B contrib/a7siii/sihevc/build_sihevc.py --verify-only`):
  - **A1–A3:** Unicorn execution of `libmpr.so` `0x223c4c` across all 14 rows (`row 9` becomes `hvc1 4:2:2 10-bit 3840x2560`; rows `1..8, 10..14` unchanged), `g_videoParamComb` row 9 check, and all 63 two-core HEVC profile rules.
  - **B1–B4:** Compiled `libJit_s3_Q19.so` / `libJit_s3_Q20.so` apply, re-apply no-op, bit-exact putback on both stock and `L19`-applied memory, 8 refusal tests (0 writes), and bit-exact rollback on `pwrite64` and `pread64` failures.
- **Not yet run on physical A7S III hardware.** Hardware proof exists on ZV-E1 2.02 (PR `#36`) and A7 IV / A7C II.
