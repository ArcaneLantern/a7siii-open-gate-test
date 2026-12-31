# `xml3x2_s3_v1` — A7S III 5.01 Scoped 3:2 XML Sidecar & Long-GOP AVC Level Fix

> **Status: OFFLINE-EMULATED ONLY — NOT yet run on physical A7S III hardware.**
> The identical mechanism is hardware-proven on Sony ZV-E1 2.02 (`ArcaneLantern/zve1-open-gate-test#35`).

RAM-only `libmpr.so` polish step for open-gate recordings on the Sony A7S III (ILCE-7SM3, firmware 5.01).

## What It Fixes

With standard open-gate steps (`L19` / `K19`), the MP4 container headers (`tkhd`, `stsd`, `PROF`) already report the true open-gate size (`3840x2560` or `4224x2816`), but two metadata outputs in `libmpr.so` still assumed stock 16:9:

1. **Sony NRT XML sidecar (`M01.XML` and embedded NRT metadata):** still wrote `pixel="3840" numOfVerticalLine="2160" aspectRatio="16:9"`, which causes Sony Catalyst Browse / Catalyst Prepare and gyro-stabilization tools to read a wrong aspect ratio.
2. **Long-GOP XAVC S `avcC` level (`0x223884`):** checked `height == 2160` (`b.eq`) instead of `height >= 2160` (`b.hs`), causing heights above `2160` (`2560`, `2816`) to fall back to H.264 Level `4.0` instead of `5.1` (`51`) / `5.2` / `6.0`.

## How `xml3x2_s3_v1` Works

All writes live in `libmpr.so` RAM only (zero overlap with `ogfile2560`, `ogfile4224`, or any other `libmpr.so` patch):

- **Scoped 84-byte AArch64 cave at `0x6e440..0x6e494`** (inside 4 whole 24-byte `R_AARCH64_ABS64` records `0x6e440..0x6e4a0` in `.rela.dyn`), hooked by a single branch at `0x254110` in `NrtMetaWrapper::Init`:
  - Triggers **only** when stock `[x20,#0x5c..0x5e]` is `3840x2160` **and** live `g_videoParamComb[0]` (`0x2d440c`) has `height > 2160` (e.g. `3840x2560` or `4224x2816`).
  - Updates `VideoLayout` (`pixel`, `numOfVerticalLine`) to the live open-gate `(width, height)` and clears `b_aspectValid = 0` so no bogus `aspectRatio="16:9"` attribute is written.
  - Leaves `1280x720`, `1920x1080`, `4096x2160`, `7680x4320`, and stock `3840x2160` 100% untouched.
  - Codec key validator (`0x251630`) runs before the hook on stock `videoInfo` and succeeds; Gyroflow `<Device>` XML metadata is untouched.
- **Long-GOP AVC level fix at `0x223884`:** `b.eq` -> `b.hs` (`0x20040054` -> `0x22040054`) so heights `> 2160` select the proper 4K+ level (`L5.1` for 23.98p/25p/29.97p, `L5.2` for 50p/59.94p, `L6.0` for 100p/119.88p), leaving `<= 2160` (`1080p` L4.1/4.2, `720p` L4.0) untouched.
- **Safe commit / rollback order:** `X37` writes the cave first, AVC level second, and hook `0x254110` **last**. `X38` restores hook `0x254110` **first**, then AVC level and cave. `X36` is read-only.

## Usage

Apply standalone or on top of an open-gate state (in one USB connection, with built-in read-only check), or combine with `--xml3x2`:

```bash
python windows/tools/camera_tests/CT6_memory_read_check/s3_apply.py xml3x2-check
python windows/tools/camera_tests/CT6_memory_read_check/s3_apply.py xml3x2
python windows/tools/camera_tests/CT6_memory_read_check/s3_apply.py xml3x2-putback
```

Or use `macos/xml3x2_apply.command` / `macos/xml3x2_putback.command` (macOS) or `windows/xml3x2_apply.cmd` / `windows/xml3x2_putback.cmd` (Windows).

## Verification Status

### Offline Unicorn Emulation (7/7 suites PASS)
Recorded in `emulation_result_xml3x2.txt` (`build_xml3x2.py` against A7S III 5.01 `libmpr.so` `59ea134f...`):
- `NrtMetaWrapper::Init` across 15 modes (`stock`, `3840x2560`, `4224x2816` x `720p`/`1080p`/`3840x2160`/`4096x2160`/`7680x4320`)
- `CalcCodecLevel` across 24 cases (`720p` L4.0, `1080p` L4.1/L4.2, `2160`/`2560`/`2816` x 7 frame rates)
- Compiled helper ELFs (`X36` check, `X37` apply cave-first/hook-last, idempotency, `X38` putback hook-first bit-exact stock, 58/58 1-bit guard/site refusals with 0 writes, 16/16 write-failure rollbacks)

### Not Yet Hardware-Tested on A7S III
- This A7S III 5.01 port has **not** yet been run on a physical A7S III camera.
- The identical mechanism was hardware-proven on a PAL ZV-E1 2.02 (`ArcaneLantern/zve1-open-gate-test#35`): open-gate `3840x2560` wrote `<VideoLayout pixel="3840" numOfVerticalLine="2560"/>` (no bogus `16:9`, `<Device>` intact) + `avcC` L5.1, while stock `1080p` stayed `1920x1080 16:9` L4.1 untouched.
