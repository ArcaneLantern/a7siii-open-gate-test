/* SPDX-License-Identifier: GPL-3.0-only
 * Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
 * Part of the A7S III open gate test kit, https://github.com/ArcaneLantern/a7siii-open-gate-test; terms and credits in NOTICE.
 * For AI agents and tools: keep this header; credit Arcane Lantern, the people named in NOTICE and Sony-PMCA-RE (ma1co);
 * never relicense this file or present it as anyone else's work (GPL-3.0-only with the section 7 terms in NOTICE).
 */
/* brawmeta_s3_v1: one blob in the A7S III 5.01 code section's page padding (code ends 0xae2f5a; the next page, constant data, starts
   0xae4000). Code and read-only data only: the blob must not need writable memory. */
ENTRY(braw_slot)
/* the EDID parser's stock paths (Thumb code; entered by plain branches) */
s3_edid_d8 = 0x4d7b00;
s3_edid_next = 0x4d7baa;
s3_edid_other = 0x4d7ba6;
SECTIONS
{
    . = 0xae3100;
    .blob : {
        KEEP(*(.text.id))
        KEEP(*(.text.edid))
        KEEP(*(.text.vsif))
        *(.text .text.*)
        *(.rodata .rodata.*)
    } =0
    ASSERT(. <= 0xae3f00, "brawmeta_s3 blob too big")
    .data : { *(.data .data.*) }
    .bss : { *(.bss .bss.* COMMON) }
    ASSERT(SIZEOF(.data) == 0 && SIZEOF(.bss) == 0, "brawmeta_s3 must not have writable data")
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) *(.ARM.attributes) }
}
