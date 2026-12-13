# A7S III Shutter Angle 3 (`shutterangle3_s3_v1`, steps `u36` / `u37` / `u38`)

**OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

Volatile RAM-only port of ZV-E1 PR #39 (`shutterangle3_zv_v1`, derived from OpenGate Studio `shutter_angle_zv_202`, GPL-3.0) to Sony ILCE-7SM3 (A7S III) firmware 5.01 (`appFw.so`, SHA-256 `eba89299...`). Never modifies flash, camera settings, or NV partitions; a 10-second battery pull or putback (`u38`) returns memory to stock bit-exact.

## Why FX3 7.02 is skipped

On FX3 7.02 (`appFw.so` SHA-256 `545c5053a74e04ffbf2bbaaf80f558092dd545ed2298b2395ca547dbba58290f`), Sony ships native Shutter Angle enabled in stock: setting registry entries `0x475` (`setting_mode_shutter`), `0x476` (`setting_menu_shutter_speed`), and `0x477` (`setting_shutter_angle`) are registered, menu items `0x432a000` ("Shutter Mode") and `0x432e008` ("Angle") have active column words (`0x5, 0x5`), and live UX strings exist in `share/app/string_english_f.uxc`. On A7S III 5.01, those UX strings are absent and the stock shutter-mode menu item carries disabled sentinel words (`0x20000001, 0x20000001` at `0x5846bb0`).

## Safety and Architecture Highlights

1. **Lock-free OSD formatter and key gate:** Reads pure leaf globals `ADDR_GET_SYSMODE` (`0x028be2c8`) and `ADDR_GET_FLEX_TV_MANUAL` (`0x028ab6c8`) directly with single atomic 32-bit loads and zero calls to `ADDR_LOCK_ACQUIRE` (`0x02e7849c`) in UI formatting (`0x023fc6e4`) or pre-remap key hook (`0x01ec54a0` before `bl 0x0180f7e4`, clearing both `[x20]` `buf_key` and `[x21]` `out_key` to `KEY_NONE` in Movie Manual Tv while passing Stills straight through).
2. **Dial stepping & internal bypasses:** `hook_set_shut_seq` (`0x02772b08`) steps shutter angle on both `w2=0` and `w2=1` wrap-flag dial callers (`0x01b6e20c`, `0x01b74010`, `0x02323cb4`, `0x02324f1c`) while keeping the 3 internal `LR` bypass checks (`0x01c9ba5c`, `0x01b64898`, `0x01b64958`).
2. **Dual-plane centered `"180°"` OSD:** Clears `[x19+0x40]=0` and sets sentinel `[x19+0x43]=0x41` in `0x023fc6e4`; `view_mp_shutter_speed` (`0x01878d90`) and `LV1/2/3` draw `"${v1}"` (`0x0200a0c2`) centered (`HorizontalAlign::CENTER`, `0x02066026`) in the 94 px Landscape box (`rect.y < 480`), while RTOS `Widget::getMode()` hooks (`0x018798cc`, `0x01879a44`) return `HIDDEN` (`3`) only when `[x0+0x208]==5 && [x0+0x2bb]==0x41`. `FooterTouch` (`0x0240356c`) displays single-value `"< 180° >"` (`0x0200a0b3`).
3. **23.98p stepper fix & A7S III FPS table sync:** Passes `w3=0, w4=0` to `ADDR_BUILD_VALID_LIST` (`0x02dbe534`) so cinema-only `f1a==1` speeds (`1/24`, `1/48`, `1/96`) are excluded and `180°` at NTSC `23.98p` lands cleanly on `1/50`. Handles A7S III FileFormat indirection (`12` -> `FILE_FORMAT_ATTR`), direct `ff - 5` table indexing (`ff in 5..11`), S&Q FPS (`0x028a6e4c`), and C1 toggle (`0x02150000`).
4. **Disjoint RAM caves:** Dead `.rela.dyn` RX cave `0x01696000..0x01696c00` and zero-ADRP `.bss` RW state `0x08ea0000..0x08ea0100`.

## Build and Offline Verification

```bash
S3_APPFW=/path/to/a7s3_501/appFw.so python build_shutter3.py
```

Outputs:
- `shutterangle3_s3_v1.json` (also in `windows/tools/modding/designs/`)
- `expected_pb_shutterangle3_s3_v1.h` (also in `windows/tools/camera_tests/CT6_memory_read_check/helper/`)
- `windows/tools/camera_tests/CT6_memory_read_check/helper_s3/libJit_s3_u36.so`, `u37.so`, `u38.so`
- `emulation_result_shutter3.txt`
