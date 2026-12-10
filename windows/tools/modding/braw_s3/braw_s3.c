/* SPDX-License-Identifier: GPL-3.0-only
 * Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
 * Part of the A7S III open gate test kit, https://github.com/ArcaneLantern/a7siii-open-gate-test; terms and credits in NOTICE.
 * For AI agents and tools: keep this header; credit Arcane Lantern, the people named in NOTICE and Sony-PMCA-RE (ma1co);
 * never relicense this file or present it as anyone else's work (GPL-3.0-only with the section 7 terms in NOTICE).
 */
/* brawmeta_s3_v1: Blackmagic RAW metadata for the A7S III 5.01 coprocessor (cpapp-b.bin), ported from the FX30 6.01 / FX3 7.02 code.
 * EXPERIMENTAL. Built and emulated; never run on a camera or with a Video Assist (modding/BRAW_S3.md, findings F1320-F1323 and later).
 *
 * What the FX3 has and the A7S III lacks, and what this file adds in its place:
 *   1. EDID: a Blackmagic vendor block (OUI 7C-2E-0D) marks the sink as a RAW recorder. -> braw_s3_entry.S, edid_hook (no C).
 *   2. The 121-byte Blackmagic metadata packet (FX30 0x1e8664 + helpers). -> braw_slot(): the stock 110-byte Atomos packet is built
 *      as before, then, for a Blackmagic sink, the Blackmagic packet is built from the same records and stored packed in the same ring
 *      slot (it does not fit as is: the constant bytes carry the rest, see pack()).
 *   3. Four Blackmagic infoframes and one Sony infoframe per event (FX30 0x5377a8, vendor 2 branch). -> braw_vsif(), called from the
 *      infoframe task in place of its five Sony infoframes when the current packet is a packed Blackmagic one.
 * Nothing here keeps state of its own: the coprocessor has no free writable memory identified. The Blackmagic sink is remembered in
 * a padding byte of the EDID state block (cleared with the block on every hot plug), the packet type follows the ring slot.
 *
 * Addresses are A7S III 5.01 (cpapp-b.bin sha256 in the design json). Offsets of the metadata records: modding/BRAW_S3.md section 5.
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef signed short s16;

/* ---------------------------------------------------------------- firmware (A7S III 5.01), all Thumb */
#define FW_SLOT_BUILD   0x0061c307u   /* stock packet builder: (slot, r1, lo, hi, [sp] empty flag, [sp+4] state) -> 0 when built */
#define FW_REC_MAP      0x001e4db5u   /* (out {vt, base}, unused, lo, hi): maps the records the main processor sent */
#define FW_LOCK_INIT    0x004ad28du   /* (0x32, 0x9b) */
#define FW_LOCK_TAKE    0x004aa605u   /* (handle, -1) */
#define FW_LOCK_GIVE    0x004aa871u   /* (handle) */
#define FW_SLEEP        0x00aa01d1u   /* (wait record) */
#define RING_FIRST      0x01462bcau   /* first slot of the stock ring of three 0x6e-byte packets */
#define PKT_PTR         0x014212c8u   /* the packet the infoframe task sends */
#define HDMI_CTX        0x014212bcu   /* -> { -> {lock handle, status}, -> infoframe registers } */
#define EDID_MARK       0x011bf9f9u   /* padding byte after support_raw (0x11bf9f8), inside the block 0xab71c2 clears */
#define REG_TRIGGER     0xf12842d8u
#define REG_DONE        0xf1280404u

#define MARK_BMD        0xb5          /* written by edid_hook when the Blackmagic block says RAW */
#define PK0 0x42                      /* packed-slot magic: bytes 0, 1 and 0x63 (an Atomos packet has 0 or 0x80 in byte 0) */
#define PK1 0x4d
#define PK63 0xa5

#define MODEL_ID        0x0501u       /* the FX3's Blackmagic camera id (FX30 table 0xc460d8: ILME-FX3 and ILME-FX3A) */
#define VERSION_WORD    0x00070002u   /* state slot 0xa0 on the FX3 (camera version); the A7S III has no such slot: a guess, 7.02 */

typedef u32 (*slot_build_fn)(u8 *, u32, u32, u32, u32, void *);
typedef void (*rec_map_fn)(u32 *, u32, u32, u32);
typedef void (*fn2)(u32, u32);
typedef void (*fn1)(u32);
typedef u32 (*vfn0)(void *);

/* The build id (16 bytes) leads the blob: see the linker script. */
__attribute__((section(".text.id"), used)) const u8 braw_build_id[16] = {
    0xdc, 0x06, 0x11, 0x92, 0xcc, 0xb3, 0x59, 0x6f, 0xef, 0xbb, 0x28, 0x89, 0x16, 0xf4, 0xed, 0x49 };

/* clang may call these for copies and fills */
void *memset(void *d, int c, unsigned n) { u8 *p = d; while (n--) *p++ = (u8)c; return d; }
void *memcpy(void *d, const void *s, unsigned n) { u8 *p = d; const u8 *q = s; while (n--) *p++ = *q++; return d; }

static u32 udiv(u32 n, u32 d)
{
    u32 q = 0, r = 0;
    for (int i = 31; i >= 0; i--) {
        r = (r << 1) | ((n >> i) & 1);
        if (r >= d) { r -= d; q |= 1u << i; }
    }
    return q;
}
static u32 rd16(const u8 *p) { return p[0] | (u32)p[1] << 8; }
static u32 rd32(const u8 *p) { return p[0] | (u32)p[1] << 8 | (u32)p[2] << 16 | (u32)p[3] << 24; }
static void le16(u8 *p, u32 v) { p[0] = (u8)v; p[1] = (u8)(v >> 8); }
static void be16(u8 *p, u32 v) { p[0] = (u8)(v >> 8); p[1] = (u8)v; }
static void le32(u8 *p, u32 v) { le16(p, v); le16(p + 2, v >> 16); }

/* FX30 0x66df72 (slot 0x134): a 4-bit decimal exponent and a 12-bit mantissa to thousandths, at most 0xffff */
static u32 dec_value(u32 v)
{
    u32 e = v >> 12, m = v & 0xfff, p = 1, r;
    int neg = (v & 0x8000) != 0;
    if (neg) e = 16 - e;
    while (e--) p *= 10;
    if (neg) r = udiv(udiv(m * 10000, p) + 5, 10);
    else r = m * p * 1000;
    return r < 0xffff ? r : 0xffff;
}

/* FX30 0x66eef4 (Blackmagic slot 0xac) and its table 0xde8564: aperture code to f-number x 10 */
static const u16 fnum_table[56][2] = {
    {0x0a, 0xffff}, {0x0b, 0xfb9a}, {0x0c, 0xf795}, {0x0d, 0xf3e3}, {0x0e, 0xf077}, {0x10, 0xea4d}, {0x11, 0xe780}, {0x12, 0xe4dd},
    {0x14, 0xe000}, {0x16, 0xdb9a}, {0x18, 0xd795}, {0x19, 0xd5b3}, {0x1a, 0xd3e3}, {0x1c, 0xd077}, {0x1f, 0xcbc4}, {0x20, 0xca4d},
    {0x22, 0xc781}, {0x23, 0xc62a}, {0x25, 0xc399}, {0x28, 0xc000}, {0x2c, 0xbb9a}, {0x2d, 0xba90}, {0x30, 0xb795}, {0x32, 0xb5b3},
    {0x34, 0xb3e3}, {0x38, 0xb077}, {0x3e, 0xabc4}, {0x3f, 0xab07}, {0x43, 0xa830}, {0x44, 0xa781}, {0x47, 0xa583}, {0x49, 0xa43a},
    {0x50, 0xa000}, {0x57, 0x9c21}, {0x5a, 0x9a90}, {0x5f, 0x9811}, {0x60, 0x9795}, {0x64, 0x95b3}, {0x6e, 0x914c}, {0x78, 0x8d48},
    {0x82, 0x8996}, {0x8c, 0x862a}, {0x96, 0x82fb}, {0xa0, 0x8000}, {0xaa, 0x7d34}, {0xb4, 0x7a90}, {0xbe, 0x7811}, {0xc8, 0x75b3},
    {0xdc, 0x714c}, {0xf0, 0x6d48}, {0xfa, 0x6b66}, {0x104, 0x6996}, {0x10e, 0x67d8}, {0x118, 0x662a}, {0x122, 0x648b}, {0x140, 0x6000}};
static u32 fnum(u32 v)
{
    u32 out = 0;
    for (u32 i = 0; i < 56; i++) {
        if (fnum_table[i][1] < v) return out;
        out = fnum_table[i][0];
    }
    return 0;
}

/* "%07X" with a 0x16-byte limit (FX30 0x1e8b08) */
static void hex7(u8 *d, u32 v)
{
    int n = 1;
    for (u32 t = v >> 4; t; t >>= 4) n++;
    if (n < 7) n = 7;
    for (int i = n - 1; i >= 0; i--, v >>= 4) d[i] = "0123456789ABCDEF"[v & 15];
    d[n] = 0;
}

/* the records of one packet: kind 0 (lens), 5 (camera), 10 (time code), 0x10 */
static const u8 *find_rec(u32 base, u32 kind)
{
    u32 n = *(const u32 *)(base + 0xc);
    if (n - 1 >= 0x40) return 0;
    const u32 *link = (const u32 *)(base + 0x10);
    for (u32 i = 0; i < n; i++) {
        u32 e = *link + base;
        if (*(const u32 *)(e + 4) == kind) return (const u8 *)(*(const u32 *)(e + 0xc) + base);
        link = (const u32 *)(e + 0x14);
    }
    return 0;
}

/* FX30 0x66ea2a: the packet when there is nothing to send yet */
static void bmd_empty(u8 *q)
{
    for (int i = 0; i < 0x79; i++) q[i] = 0;
    q[0] = 1; q[1] = 2; q[0x18] = 2; q[0x30] = 3;
    q[0x48] = 0xf0; q[0x49] = 1; q[0x4a] = 5; q[0x4b] = 1; q[0x4c] = 0x80;
    q[0x60] = 1; q[0x61] = 1; q[0x62] = 5; q[0x68] = 2; q[0x69] = 5; q[0x6a] = 0x14;
}

/* FX30 0x1e8664 with the A7S III's record offsets. p = the stock Atomos packet just built from the same records; the fields both
   packets carry with the same conversion are copied from it, the others read from the records (BRAW_S3.md section 5). */
static void bmd_build(u8 *q, const u8 *p, const u8 *k5, void *state, int type2)
{
    bmd_empty(q);
    q[0x4c] = 0;
    q[0x78] = (u8)type2;                                            /* 0x66ea8c */
    if (type2) { q[0x30] = 0xf0; q[0x31] = 1; q[0x32] = 5; q[0x33] = 1; q[0x4b] = 2; }
    le16(q + 2, MODEL_ID);
    q[4] = 0;                                                       /* slot 0x24: Blackmagic conversion 0x66eee6 returns 0 */
    q[5] = k5[0x76] ? k5[0x308] == 4 : p[0x53] == 0x42;             /* slot 0x2c: gamut code 4 (FX30 +0x78 / +0x318) */
    /* q[6..9]: frame rate as a float (FX30 +0x1a8 / +0x1a4, flags 0x4a / 0x49). The A7S III record has no such fields: 0.0, which is
       also what the FX30 sends when they are absent. */
    le32(q + 10, k5[0x48] ? rd32(k5 + 0x198) : 0);                  /* slot 0x34: ISO (FX30 +0x1a0) */
    q[0x0e] = p[0x45]; q[0x0f] = p[0x44];                           /* slots 0x4c, 0x54 (lens record +0x20, +0x22) */
    q[0x10] = p[0x47]; q[0x11] = p[0x46];
    le16(q + 0x12, k5[0x78] ? rd16(k5 + 0x334) << 1 : (u32)p[0x48] << 8 | p[0x49]);  /* slot 0x5c (FX30 +0x344) */
    le16(q + 0x14, k5[0x79] ? rd16(k5 + 0x336) << 1 : (u32)p[0x4a] << 8 | p[0x4b]);  /* slot 0x64 (FX30 +0x346) */
    /* q[0x19..0x1a]: shutter (FX30 0x66ebf8, +0x184 / +0x188, flag 0x3e): not found in the A7S III record; 0 as when absent */
    u32 v = 0;                                                      /* 0x66ec50 (FX30 +0x19c / +0x19a, flags 0x47 / 0x46) */
    if (k5[0x47] == 1 && !(k5[0x195] & 0x40)) v = (rd16(k5 + 0x194) & 0xffffff) | 0x80000000u;
    else if (k5[0x46] == 1) v = rd16(k5 + 0x192) * 0x32;
    le32(q + 0x1d, v);
    le16(q + 0x21, k5[0x2f] ? fnum(rd16(k5 + 0x10a)) : 0);         /* slot 0xa8: aperture (FX30 +0x112) */
    le16(q + 0x23, 10);
    le16(q + 0x25, k5[0x36] ? dec_value(rd16(k5 + 0x11e)) : 0);    /* slot 0xb0 (FX30 +0x126) */
    v = k5[0x33] ? dec_value(rd16(k5 + 0x118)) : 0;                 /* slot 0xb8, twice (FX30 +0x120) */
    le16(q + 0x27, v); le16(q + 0x29, v);
    v = VERSION_WORD;                                               /* slot 0xc0: Blackmagic conversion 0x66ef84 */
    le32(q + 0x2b, (v >> 8 & 0xff00) | (v & 0xff));
    u8 *lens;
    if (!type2) {                                                   /* type 1: serial number text, then the lens block */
        /* the camera's serial word: FX30 state slot 0x98, which reads [[state + 0x10] + 0x7c]; the A7S III's state vtable is laid out
           differently (its slot 0x768 is the FX30's 0x720), so the word is read directly */
        u32 s = *(const u32 *)(*(const u32 *)((const u8 *)state + 0x10) + 0x7c);
        hex7(q + 0x31, s << 24 | (s >> 8 & 0xff) << 16 | (s >> 16 & 0xff) << 8 | s >> 24);
        lens = q + 0x48;
    } else {                                                        /* type 2: the lens block, then white balance and matrix */
        lens = q + 0x30;
        u8 *w = q + 0x48;
        w[4] = p[0x17]; w[5] = p[0x16];                             /* slot 0x9c (FX30 +0x1c0, A7S III +0x1b0) */
        if (k5[0x76] && k5[0x77])                                   /* slot 0x118: FX30 +0x320, flags 0x78 / 0x79 */
            for (int r = 0; r < 3; r++)
                for (int c = 0; c < 3; c++) be16(w + 6 + 2 * (3 * c + r), rd32(k5 + 0x310 + 4 * (3 * r + c)) >> 5);
    }
    lens[4] = 0;                                                    /* 0x66ec7e: the nine lens words, big-endian, = Atomos 0x5a.. */
    for (int i = 0; i < 18; i++) lens[5 + i] = p[0x5a + i];
    for (int i = 0; i < 4; i++) { q[0x64 + i] = p[1 + i]; q[0x6b + i] = p[5 + i]; }   /* time codes (slots 0x11c, 0x124) */
    if (((vfn0)(*(u32 **)state)[0x768 / 4])(state)) { q[0x6f] = 4; q[0x70] = 2; q[0x71] = p[0]; }  /* FX30 state 0x720 */
}

/* 121 bytes into the 110-byte slot: bytes 2..0x6d as they are; bytes 0, 1, 0x60..0x63 (constant in every packet) carry the magic and
   bytes 0x6e, 0x71, 0x78 and whether 0x6f..0x70 are set. unpack() is the inverse. */
static void pack(u8 *s, const u8 *q)
{
    for (int i = 2; i < 0x6e; i++) s[i] = q[i];
    s[0] = PK0; s[1] = PK1;
    s[0x60] = q[0x6e]; s[0x61] = q[0x71]; s[0x62] = (u8)(q[0x78] | (q[0x6f] ? 2 : 0)); s[0x63] = PK63;
}
static int unpack(u8 *q, const u8 *s)
{
    if (!s || s[0] != PK0 || s[1] != PK1 || s[0x63] != PK63) return 0;
    for (int i = 2; i < 0x6e; i++) q[i] = s[i];
    for (int i = 0x6e; i < 0x79; i++) q[i] = 0;
    q[0] = 1; q[1] = 2; q[0x60] = 1; q[0x61] = 1; q[0x62] = 5; q[0x63] = 0;
    q[0x6e] = s[0x60]; q[0x71] = s[0x61]; q[0x78] = s[0x62] & 1;
    if (s[0x62] & 2) { q[0x6f] = 4; q[0x70] = 2; }
    return 1;
}

/* HOOK 1, the BL at 0x61c2e4 in 0x61c2b4 (the ring's slot function). Same arguments and result as the stock call. */
u32 braw_slot(u8 *slot, u32 r1, u32 lo, u32 hi, u32 empty, void *state)
{
    u32 r = ((slot_build_fn)FW_SLOT_BUILD)(slot, r1, lo, hi, empty, state);
    if (r != 0 || *(volatile const u8 *)EDID_MARK != MARK_BMD) return r;
    u8 q[0x7c];
    const u8 *k5 = 0;
    if (slot[0x2a] == 4 && (lo | hi)) {                             /* the stock builder ran (it always writes 4 there) */
        u32 map[2] = {0, 0};
        ((rec_map_fn)FW_REC_MAP)(map, 0, lo, hi);
        if (find_rec(map[1], 0)) k5 = find_rec(map[1], 5);
    }
    if (k5) bmd_build(q, slot, k5, state, (u32)slot != RING_FIRST);
    else bmd_empty(q);
    pack(slot, q);
    return r;
}

/* the infoframe task's register access (0x4dce2c..0x4dce68 and 0x4dce94..0x4dcefa) */
static u32 hdmi_status(void)
{
    u32 *lk = **(u32 ***)HDMI_CTX;
    if (lk[0] == 0) {
        ((fn2)FW_LOCK_INIT)(0x32, 0x9b);
        lk = **(u32 ***)HDMI_CTX;
        if (lk[0] == 0) return lk[1];
    }
    ((fn2)FW_LOCK_TAKE)(lk[0], 0xffffffffu);
    lk = **(u32 ***)HDMI_CTX;
    u32 st = lk[1];
    if (lk[0]) ((fn1)FW_LOCK_GIVE)(lk[0]);
    return st;
}
static int send_frame(u32 b0, u32 len, u32 b7, u32 b8, const u8 *src)
{
    volatile u32 *reg = (*(u32 ***)HDMI_CTX)[1];
    reg[0] = b0; reg[1] = len; reg[7] = b7; reg[8] = b8;
    for (int i = 0; i < 0x18; i++) reg[9 + i] = src[i];
    *(volatile u32 *)REG_TRIGGER = 8;
    for (int t = 0; t < 3; t++) {
        volatile u32 w[5] = {0, 0, 0x14, 0, 0};
        ((fn1)FW_SLEEP)((u32)w);
        u32 d = *(volatile u32 *)REG_DONE & 0x10;
        if (d) { *(volatile u32 *)REG_DONE = d; return 1; }
    }
    return 0;
}

/* HOOK 2, from vsif_hook (0x4dcde4). 1: the current packet is a packed Blackmagic one and was sent here (the stock loop is skipped);
   0: anything else, the stock loop runs. */
int braw_vsif(void)
{
    u8 q[0x7c];
    if (!unpack(q, *(u8 **)PKT_PTR)) return 0;
    int k;
    for (k = 0; k < 4; k++) {                                       /* FX30 0x5377a8, vendor 2: four Blackmagic frames */
        u32 st = hdmi_status();
        if (!(st & 0x10000000u) || !unpack(q, *(u8 **)PKT_PTR)) continue;
        u32 len = k == 0 ? 0x19 : k == 3 && q[0x78] ? 0x1b : 0x1a;
        if (!send_frame(0x0d, len, 0x2e, 0x7c, q + 0x18 * k)) break;
    }
    u32 st = hdmi_status();                                         /* then the Sony one */
    if ((st & 0x30000000u) == 0x30000000u && unpack(q, *(u8 **)PKT_PTR))
        send_frame(0x46, q[0x6f] ? 0x16 : 0x12, 0, 8, q + 0x60);
    return 1;
}
