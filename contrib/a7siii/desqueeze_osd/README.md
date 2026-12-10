# A7S III (5.01) De-Squeeze AF Box Fix & Anamorphic 1.7x Ratio (`desqueeze_af_s3_v1` / `anamorphic_17x_s3_v1`)

> **Status:** **OFFLINE-EMULATED ONLY — NOT YET RUN ON PHYSICAL HARDWARE.**
> Volatile `cpapp-b.bin` RAM only. Zero firmware or flash/NVRAM writes. A 10-second battery pull (or `*-putback`) restores stock.

Ported from ZV-E1 PR #54 (`dsq_af` + `1.7x/1.8x` anamorphic ratios).

## Stock A7S III 5.01 vs Non-Stock Verification

Verified against unpacked A7S III 5.01 `cpapp-b.bin`:
- **Stock `1.8x` already present:** A7S III 5.01 already ships `De-Squeeze` codes `1=1.3x`, `2=1.5x`, **`3=1.8x`**, `4=2.0x` in `SetDeSqueeze` (`0x60be74`: `cmp r1, #5`), `desqueeze_ratio` (`0x1e4e50`), and `hdmi_desqueeze_ratio` (`0x1e5364`).
- **Missing `1.7x` (`anamorphic_17x_s3_v1`, steps `d46..d48` — 65 sites, 8 guards):** Expands `SetDeSqueeze` (`cmp r1, #5 -> #6`) and hooks `desqueeze_ratio` (`0x1e4e74`) and `hdmi_desqueeze_ratio` (`0x1e5378`) to support `code 5 = 1.7x` (`45/136` on 16:9, `20/51` on 3:2, `90/289` on 17:9) with runtime 3:2/open-gate detection (`*(u8*)0x1e4f9a == 2` / `*(u8*)0x1e4fe2 != 0` / `0x8c0` or `0x820`), preserving all 4 stock codes cleanly.
- **AF / Tracking Frame Fix (`desqueeze_af_s3_v1`, steps `d43..d45` — 95 sites, 6 guards):** Hooks `cpActAfWindow` (`0x12853c`) and `cpActTrackingFrame` (`0x129934`) so focus/tracking box validation passes under de-squeeze scaling and HDMI 3:2 panel framing (`panel_idx == 2` and 2B window).

Caves sit strictly inside the executable `.text` tail (`< 0xae4000`, where `cpapp-b.bin` startup MMU `0x108398..0x108780` / table `0x12812c` switches from `XN=0` `.text` to `XN=1` `.rodata`) at `0x00ae39a0..0x00ae3b14` (AF, 372 B; window `0xae39a0..0xae3b40`, 16 B all-zero pre-guard `0x00ae3990..0x00ae39a0`, 16 B all-zero post-guard `0x00ae3b14..0x00ae3b24`) and `0x00ae3b50..0x00ae3c48` (1.7x, 248 B; window `0xae3b50..0xae3cf0`, 16 B all-zero pre-guard `0x00ae3b40..0x00ae3b50`, 16 B all-zero post-guard `0x00ae3c48..0x00ae3c58`), completely disjoint from `brawmeta_s3_v1` (`<= 0xae3974`), `hdmi32_pro_s3_v1` (`0xae2f70..0xae3180`), `hfr-fallback` (`>= 0xae3d00`, `0xae3d00..0xae3e10`), and `ddxbase_s3_v1` (`>= 0xae3f30`).
