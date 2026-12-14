#!/usr/bin/env python3
"""fix_data.py NET OUT.npz DIR [DIR ...] (2026-12-13): the death fixes found by death_fix.py (native/starts/DIR/fixes.txt) as training
decisions, in expert_data.py's format (obs float16, act int8) for ppo.py --expert / --bc. For each death, its fix is the earliest
moment whose best press lived at least --gain more often than the player's own play; from that saved state the press is replayed
for its hold (the network plays while the mask forbids it, as in death_fix.py) and every decision's observation is kept with the press."""
import argparse, os, sys
import numpy as np
H = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, f"{H}/tools/rl")
from dkenv import DKEnv
from net import Net, masked
import torch
torch.set_num_threads(1)

ap = argparse.ArgumentParser()
ap.add_argument("net"); ap.add_argument("out"); ap.add_argument("dirs", nargs="+")
ap.add_argument("--hidden", type=int, default=512)
ap.add_argument("--k", type=int, default=2); ap.add_argument("--delay", type=int, default=4)
ap.add_argument("--gain", type=float, default=0.25)
a = ap.parse_args()
NAMES = ["wait", "left", "right", "up", "down", "jump", "jump left", "jump right"]

fixes = []
for d in a.dirs:
    seen = set()
    for l in open(f"{H}/native/starts/{d}/fixes.txt"):
        p = l.split()
        if p[0] == "summary:" or p[0] in seen: continue
        own, n = map(int, p[4].split("/"))
        best = l.split("best=")[1].rsplit(" ", 1)
        press, hold = best[0].rsplit(":", 1); got = int(best[1].split("/")[0])
        if (got - own) / n >= a.gain:
            seen.add(p[0]); fixes.append((p[2], NAMES.index(press), int(hold)))
print(f"{len(fixes)} fixes")

R = DKEnv(1, k=a.k, delay=a.delay, label="x"); R.reset()
P = R.procs[0]; obs, act = [], []
net = Net(R.nfeat, a.hidden); net.load_state_dict(torch.load(a.net, map_location="cpu")["net"], strict=False); net.eval()


def greedy(f):
    with torch.no_grad():
        t = torch.as_tensor(np.asarray([f], np.float32))
        return int(masked(net(t)[0], t).argmax(-1)[0])


for name, c, h in fixes:
    P.stdin.write(f"r {name}\n"); n = 0; d = 0
    while n < h:
        d, rw, out, f = R._read(P)
        if d: break
        # masked (on a ladder, in a jump): the network plays, as in death_fix.py
        if f[-8 + c] <= 0.5: P.stdin.write(f"a {greedy(f)}\n"); n += 1; continue
        obs.append(np.asarray(f, np.float16)); act.append(c)
        P.stdin.write(f"a {c}\n"); n += 1
    # finish the game quietly so the next r starts clean (not when it already ended: a read then waits forever)
    while not d:
        d, rw, out, f = R._read(P)
        if d: break
        P.stdin.write("a 0\n")
np.savez(a.out, obs=np.array(obs), act=np.array(act, np.int8))
print(f"{len(act)} decisions; presses {np.bincount(np.array(act), minlength=8).tolist()}")
