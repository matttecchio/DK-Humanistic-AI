#!/usr/bin/env python3
"""rollout_proxy.py [--dice 8] [--horizon 120]: could he choose like the oracle in real time? (Matt, 2026-11-26) An in-game rollout
can run the real engine on re-rolled dice, but not his full play after the move: only the move, then standing still, for a short
horizon. This replays that proxy at the value map's weak moments and at safe controls (runs/weak_options.jsonl): his own play and
the six raw moves (held 45 frames, then still), DICE new dice, stopped HORIZON frames on. Then: does the proxy's best move agree with
the full oracle (10 dice, 6 s, his play after)? If he followed the proxy whenever it beats his own by a margin, what is the real
6-s gain (weak moments: from the labels; safe moments: measured here, own vs the move, 10 dice)? Output: runs/rollout_proxy.txt."""
import argparse, collections, json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats
from scenario_test import run_rows, H
L, R, U, D, J = 1, 2, 4, 8, 16
ap = argparse.ArgumentParser(); ap.add_argument("--dice", type=int, default=8); ap.add_argument("--horizon", type=int, default=120); ap.add_argument("--safe", type=int, default=300); ap.add_argument("--skip_weak", action="store_true"); ap.add_argument("--out", default="rollout_proxy.txt")
a = ap.parse_args()
hold = a.horizon - 46
MOVES = {"left": f"S:{L}:45,0:{hold + 1}:x", "right": f"S:{R}:45,0:{hold + 1}:x", "up": f"S:{U}:45,0:{hold + 1}:x", "down": f"S:{D}:45,0:{hold + 1}:x", "jump left": f"S:{J | L}:46,0:{hold}:x", "jump right": f"S:{J | R}:46,0:{hold}:x"}
ALTS = list(MOVES)
recs = [json.loads(l) for l in open(f"{H}/runs/weak_options.jsonl")]
weak = [r for r in recs if r["grp"] == "weak"] if not a.skip_weak else []; safe = [r for r in recs if r["grp"] == "safe"][300:300 + a.safe] if a.skip_weak else [r for r in recs if r["grp"] == "safe"][:a.safe]
lab = {}
for b in ("hv2", "hv3"):
    for l in open(f"{H}/runs/{b}/labels2.jsonl"):
        r = json.loads(l); lab[(r["id"], r["f"])] = r
games = {}
for b in ("hv2", "hv3"):
    stats.use_starts(b)
    for g in stats.load(b, inputs=True): games[(b, g["id"])] = g
stats.ensure_ram(); grid = stats.grid_dir(); shutil.rmtree(grid, ignore_errors=True); os.makedirs(grid, exist_ok=True); os.environ["SHOW_GRID"] = grid
os.environ["DICE"] = "1"; os.environ.pop("FAST_FORCE", None)
def base(r):
    sdir = "m2" if r["batch"] == "hv2" else "m3"; f0 = r["f"] - 24
    return games[(r["batch"], r["id"])]["inp"] + f" X:{sdir}/{r['id']}_{f0}:{f0}"
# stage A: the proxy rollouts
os.environ["STOP_AFTER"] = str(a.horizon); os.environ["ANALYSIS_LABEL"] = f"Real-time proxy: each move, {a.horizon / 60:.0f} s, no player"
rows, keys = [], []
for r in weak + safe:
    for t in range(1, a.dice + 1):
        rows.append((r["id"], r["f"], 500 + t, base(r))); keys.append((r["id"], r["f"], "own"))
        for k, sq in MOVES.items(): rows.append((r["id"], r["f"], 500 + t, base(r) + " " + sq)); keys.append((r["id"], r["f"], k))
print(f"stage A: {len(weak)} weak + {len(safe)} safe moments, {len(rows)} replays", flush=True)
out = run_rows(rows, 1, prefix="r1_", full=True)
prox = collections.defaultdict(lambda: collections.defaultdict(list))
for (gid, f, k), o in zip(keys, out): prox[(gid, f)][k].append(o is not None and o["outcome"] in ("clear", "alive"))
P = {k: {m: sum(v) / len(v) for m, v in d.items()} for k, d in prox.items()}
# stage B: the real 6-s cost of following the proxy at safe moments (margin 0.25 and up are subsets of the 0.25 fires)
fires_safe = []
for r in safe:
    p = P.get((r["id"], r["f"]))
    if not p or "own" not in p: continue
    best = max(ALTS, key=lambda m: p.get(m, 0))
    if p[best] - p["own"] >= 0.25: fires_safe.append((r, best))
os.environ["STOP_AFTER"] = "360"; os.environ["ANALYSIS_LABEL"] = "Real-time proxy: the 6-s cost of its fires at safe moments"
rows, keys = [], []
for r, best in fires_safe:
    for t in range(1, 11):
        rows.append((r["id"], r["f"], 600 + t, base(r))); keys.append((r["id"], r["f"], "own"))
        rows.append((r["id"], r["f"], 600 + t, base(r) + " " + f"S:{ {'left': L, 'right': R, 'up': U, 'down': D, 'jump left': J | L, 'jump right': J | R}[best] }:{46 if 'jump' in best else 45}:x")); keys.append((r["id"], r["f"], "move"))
print(f"stage B: {len(fires_safe)} safe fires to cost, {len(rows)} replays", flush=True)
out = run_rows(rows, 1, prefix="r1_", full=True) if rows else []
cost = collections.defaultdict(lambda: collections.defaultdict(list))
for (gid, f, k), o in zip(keys, out): cost[(gid, f)][k].append(o is not None and o["outcome"] in ("clear", "alive"))
lines = []
# agreement on the weak moments
agree = 0; n = 0; top2 = 0
for r in weak:
    p = P.get((r["id"], r["f"])); L6 = lab[(r["id"], r["f"])]["acts"]
    if not p or "own" not in p: continue
    n += 1; pb = max(ALTS, key=lambda m: p.get(m, 0)); ob = max(ALTS, key=lambda m: L6[m])
    agree += pb == ob; top2 += L6[pb] >= L6[ob] - 0.1
lines.append(f"weak moments ({n}): the {a.horizon / 60:.0f}-s no-player proxy's best move is the full oracle's best at {100 * agree / max(1, n):.0f}%, within 10 points of it at {100 * top2 / max(1, n):.0f}%")
lines.append("following the proxy whenever its best move beats his own by the margin (real 6-s values; weak 0.9% / safe 99% of moments):")
for margin in (0.25, 0.4, 0.5, 0.75):
    fw = [(r, max(ALTS, key=lambda m: P[(r['id'], r['f'])].get(m, 0))) for r in weak if (r["id"], r["f"]) in P and "own" in P[(r["id"], r["f"])] and max(P[(r["id"], r["f"])].get(m, 0) for m in ALTS) - P[(r["id"], r["f"])]["own"] >= margin]
    fs = [(r, b) for r, b in fires_safe if max(P[(r["id"], r["f"])].get(m, 0) for m in ALTS) - P[(r["id"], r["f"])]["own"] >= margin]
    gw = sum(lab[(r["id"], r["f"])]["acts"][b] - lab[(r["id"], r["f"])]["acts"]["own"] for r, b in fw) / max(1, len(fw))
    gs = sum(sum(cost[(r["id"], r["f"])]["move"]) / 10 - sum(cost[(r["id"], r["f"])]["own"]) / 10 for r, b in fs) / max(1, len(fs))
    tp = len(fw) / max(1, len(weak)) * 0.9; fp = len(fs) / max(1, len(safe)) * 99
    lines.append(f"  margin {margin:.2f}: fires at {len(fw)}/{len(weak)} weak (real gain {100 * gw:+.0f} pts each) and {len(fs)}/{len(safe)} safe (real cost {100 * gs:+.0f} pts each) -> per 100 moments true {tp:.2f}, false {fp:.2f}; net {100 * (tp * gw + fp * gs):+.2f} points of survival per 100 moments")
print("\n".join(lines)); open(f"{H}/runs/{a.out}", "w").write("\n".join(lines) + "\n")
