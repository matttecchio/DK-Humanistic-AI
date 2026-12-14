#!/usr/bin/env python3
"""vid_render.py (2026-12-13): draws Donkey Kong's screen from video and sprite RAM (0x7000-0x77FF) with the arcade ROM's own
graphics (~/.mame/roms/dkong.zip) and MAME's palette, as MAME's dkong video does: the 32x32 tilemap at 0x7400 (colour from v-5e by
column and row group), then the sprites at 0x7000 + bank * 0x200. dkh has no screen, so env.lua's VIDREC saves these bytes for the
last seconds before a death and this turns them into frames. The frame is the machine's own 256x224 (MAME's pixels(), before the
cabinet's rotation), as raw BGRA.
  vid_render.py FILE.vid OUT.raw          (one .vid from env.lua VIDREC)
  vid_render.py --check REF.bin           (frames dumped from MAME: 0x800 RAM bytes + 256x224 BGRA each; bank/palette guessed)"""
import os, sys, zipfile
import numpy as np

Z = zipfile.ZipFile(os.path.expanduser("~/.mame/roms/dkong.zip"))
rom = lambda n: np.frombuffer(Z.read(n), np.uint8)
G1 = np.concatenate([rom("v_5h_b.bin"), rom("v_3pt.bin")])
G2 = np.concatenate([rom("l_4m_b.bin"), rom("l_4n_b.bin"), rom("l_4r_b.bin"), rom("l_4s_b.bin")])
P2K, P2J, P5E = rom("c-2k.bpr"), rom("c-2j.bpr"), rom("v-5e.bpr")

bits = lambda b: (b[..., None] >> np.arange(7, -1, -1)) & 1
# characters: 256 of 8x8, plane 1 (high bit) in the second ROM
CH = (bits(G1[0x800:].reshape(256, 8)) << 1) | bits(G1[:0x800].reshape(256, 8))
# sprites: 128 of 16x16, left 8 px from the first quarter of each plane, right 8 from the second; high plane in the second half
lo, hi = G2[:0x1000], G2[0x1000:]
SP = np.concatenate([(bits(hi[:0x800].reshape(128, 16)) << 1) | bits(lo[:0x800].reshape(128, 16)),
                     (bits(hi[0x800:].reshape(128, 16)) << 1) | bits(lo[0x800:].reshape(128, 16))], axis=2)


def palette():
    """MAME 0.264's own 256 pens for dkong (tools/rl/dkong_palette.txt, ARGB, read with palette:pen_color in MAME's Lua): pen
    colour * 4 + pen, colour = PROM colour + 16 * palette bank; pen 0 of each group is black."""
    argb = [int(l, 16) for l in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "dkong_palette.txt"))]
    return np.array([[(c >> 0) & 255, (c >> 8) & 255, (c >> 16) & 255, 255] for c in argb], np.uint8)


PAL = palette()


def draw(ram, sbank, pbank, flip=1):
    """One frame (256 wide, 224 high, BGRA) from 0x800 bytes of 0x7000-0x77FF. Drawn unflipped, then turned 180 degrees when the
    flip latch is set, as in play (MAME's frames of play matched the turned drawing: 96% of pixels from the tiles alone, 99% with sprites)."""
    idx = np.zeros((256, 256), np.int32)
    vr = ram[0x400:0x800]
    for t in range(1024):
        row, col = divmod(t, 32)
        c = (P5E[col + 32 * (row // 4)] & 0x0F) + 16 * pbank
        idx[row * 8:row * 8 + 8, col * 8:col * 8 + 8] = CH[vr[t]] + 4 * c
    sr = ram[sbank * 0x200:sbank * 0x200 + 0x200]
    for o in range(0, 0x200, 4):
        if not sr[o]:
            continue
        x, y = int(sr[o + 3]) - 8, 246 - int(sr[o])
        code = (sr[o + 1] & 0x7F) | ((sr[o + 2] & 0x40) << 1)
        c = (sr[o + 2] & 0x0F) + 16 * pbank
        im = SP[code & 0x7F]
        if sr[o + 2] & 0x80: im = im[:, ::-1]
        if sr[o + 1] & 0x80: im = im[::-1]
        for yy in range(16):
            for xx in range(16):
                p = im[yy, xx]
                if p and 0 <= y + yy < 256 and 0 <= x + xx < 256:
                    idx[y + yy, x + xx] = p + 4 * c
    if flip: idx = idx[::-1, ::-1]
    return PAL[idx[16:240]]


if __name__ == "__main__":
    if sys.argv[1] == "--check":
        d = open(sys.argv[2], "rb").read(); fsz = 0x800 + 256 * 224 * 4
        for i in range(len(d) // fsz):
            ram = np.frombuffer(d[i * fsz:i * fsz + 0x800], np.uint8)
            ref = np.frombuffer(d[i * fsz + 0x800:(i + 1) * fsz], np.uint8).reshape(224, 256, 4)
            best = max(((sb, pb) for sb in (0, 1) for pb in range(4)), key=lambda q: (np.abs(draw(ram, *q)[..., :3].astype(int) - ref[..., :3]).max(2) < 60).mean())
            img = draw(ram, *best)
            same = (img[..., :3] == ref[..., :3]).all(2).mean()
            near = (np.abs(img[..., :3].astype(int) - ref[..., :3]).max(2) < 60).mean()
            print(f"frame {i}: bank {best[0]} palette {best[1]}: exact {same:.3f}, within 60 {near:.3f}")
            if i == 0:
                open(sys.argv[2] + ".mine.raw", "wb").write(img.tobytes()); open(sys.argv[2] + ".ref.raw", "wb").write(ref.tobytes())
        sys.exit()
    src, dst = sys.argv[1], sys.argv[2]
    d = open(src, "rb").read(); nl = d.index(b"\n"); head = d[:nl].decode().split(); body = d[nl + 1:]
    with open(dst, "wb") as f:
        for i in range(int(head[-1])):
            fr = np.frombuffer(body[i * 2051:(i + 1) * 2051], np.uint8)
            f.write(draw(fr[3:], int(fr[0]), int(fr[1]), int(fr[2])).tobytes())
    print(" ".join(head))
