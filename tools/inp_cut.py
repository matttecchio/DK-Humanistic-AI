#!/usr/bin/env python3
"""inp_cut.py INP FRAME OUT (2026-12-04): a MAME .inp cut after FRAME frames. MAME plays the recording back to that frame and then,
the file being over, hands the controls to the live inputs: our player takes over the expert's game there (tools/expert_takeover.py).
Format (MAME 0.2xx, INP 3.0): a 64-byte header, then a zlib stream of fixed 72-byte frame records (s32 seconds, s64 attoseconds,
u32 speed, 14 u32 port values for dkong). States saved from a playback session freeze MAME on reload, hence this route."""
import sys, zlib
inp, frame, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
f = open(inp, "rb").read()
assert f[:8] == b"MAMEINP\0", "not a MAME inp"
d = zlib.decompressobj(); data = d.decompress(f[64:])
REC = 72
n = len(data) // REC
assert frame <= n, f"only {n} frames in the recording"
open(out, "wb").write(f[:64] + zlib.compress(data[:frame * REC], 6))
print(f"{out}: {frame} of {n} frames")
