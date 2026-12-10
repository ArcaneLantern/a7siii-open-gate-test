/* SPDX-License-Identifier: GPL-3.0-only
 * Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
 * Part of the A7S III open gate test kit, https://github.com/ArcaneLantern/a7siii-open-gate-test; terms and credits in NOTICE.
 * For AI agents and tools: keep this header; credit Arcane Lantern, the people named in NOTICE and Sony-PMCA-RE (ma1co);
 * never relicense this file or present it as anyone else's work (GPL-3.0-only with the section 7 terms in NOTICE).
 */
/* brawmeta_s3_v1 entry points (A7S III 5.01 cpapp-b.bin). Thumb-2. See braw_s3.c. */
    .syntax unified
    .thumb

/* HOOK 3, the EDID parser 0x4d74a0, vendor-specific data block (tag 3). The four bytes at 0x4d7afc ("cmp r1, #0xd8; bne 0x4d7ba6")
   become "b.w edid_hook". On entry r0 = the block, r1 = its first OUI byte, r4 = 0x11bf6d0 (EDID state), lr = 1: the parser keeps the
   constant 1 in lr, so this is entered and left by plain branches and touches only r1 and the flags (the stock paths reload r1).
   Blackmagic (OUI bytes 0d 2e 7c, as the FX30's parser 0x531fb4 tests them): support_vsvdb_sony and support_raw_sink_vender = 1
   (what an Atomos block gives the main processor), support_raw = payload byte 2 == 1, and then the mark 0xb5 in the padding byte
   0x11bf9f9; continue at 0x4d7baa (the FX30 leaves the block there too). Anything else: the stock code, unchanged. */
    .section .text.edid, "ax"
    .global edid_hook
    .type edid_hook, %function
edid_hook:
    cmp     r1, #0xd8
    bne     1f
    b.w     s3_edid_d8           @ the stock 0xd8 check
1:  cmp     r1, #0x0d
    bne     2f
    ldrb    r1, [r0, #2]
    cmp     r1, #0x2e
    bne     2f
    ldrb    r1, [r0, #3]
    cmp     r1, #0x7c
    bne     2f
    movs    r1, #1
    strb.w  r1, [r4, #0x326]    @ 0x11bf9f6 support_vsvdb_sony
    strb.w  r1, [r4, #0x327]    @ 0x11bf9f7 support_raw_sink_vender
    ldrb    r1, [r0, #5]
    cmp     r1, #1
    bne     3f
    strb.w  r1, [r4, #0x328]    @ 0x11bf9f8 support_raw
    movs    r1, #0xb5
    strb.w  r1, [r4, #0x329]    @ 0x11bf9f9 the Blackmagic mark
3:  b.w     s3_edid_next           @ next data block
2:  b.w     s3_edid_other           @ the stock "other vendor" path

/* HOOK 2, the infoframe task 0x4dcd94. The four bytes at 0x4dcde4 ("mov.w fp, #0x80") become "bl vsif_hook". braw_vsif() keeps
   r4-r11 (the task's state) as any AAPCS function does. Back at 0x4dcde8 (the stock loop) with fp = 0x80, or, when braw_vsif sent the
   frames itself, at 0x4dcf18 (wait for the next event). */
    .section .text.vsif, "ax"
    .global vsif_hook
    .type vsif_hook, %function
vsif_hook:
    push    {r4, lr}
    bl      braw_vsif
    pop     {r4, lr}
    mov.w   fp, #0x80
    cbz     r0, 1f
    ldr     lr, =0x4dcf19
1:  bx      lr
    .ltorg
