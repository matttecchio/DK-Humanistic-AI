#!/usr/bin/env python3
"""filter_data.py IN.npz OUT.npz [--run r5f] [--maxleft 2] [--minleft 0] [--cleared]: a slice of imitation data (tools/rl/collect.py)
for one curriculum stage: keeps the decision frames with between minleft and maxleft rivets left (features 12-19 are the rivets
still in), and with --cleared only the games the fast player cleared (outcomes from runs/RUN/games_*.jsonl)."""
import argparse, glob, json, os
import numpy as np
H = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ap = argparse.ArgumentParser(); ap.add_argument("inp"); ap.add_argument("out"); ap.add_argument("--run", default="r5f")
ap.add_argument("--maxleft", type=int, default=8); ap.add_argument("--minleft", type=int, default=0); ap.add_argument("--cleared", action="store_true")
a = ap.parse_args()
z = np.load(a.inp); left = np.rint(z["feats"][:, 12:20].astype(np.float32).sum(1)).astype(int)
keep = (left >= a.minleft) & (left <= a.maxleft)
if a.cleared:
    won = {g["id"] for fn in glob.glob(f"{H}/runs/{a.run}/games_*.jsonl") for g in map(json.loads, open(fn)) if g["outcome"] == "clear"}
    keep &= np.isin(z["gid"], list(won))
np.savez_compressed(a.out, feats=z["feats"][keep], acts=z["acts"][keep], rets=z["rets"][keep], gid=z["gid"][keep])
print(f"{keep.sum()} of {len(keep)} samples kept ({len(np.unique(z['gid'][keep]))} games); rivets left counts {np.bincount(left[keep], minlength=9).tolist()}; presses {np.bincount(z['acts'][keep].astype(int), minlength=8).tolist()}")
