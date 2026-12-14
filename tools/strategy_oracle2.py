#!/usr/bin/env python3
"""strategy_oracle2.py [--n 300] [--dice 8] [--maxleft 4]: the experts' waiting spots as destinations (2026-12-03). The first oracle's +11.4 was
hindsight noise (verified -0.7). This one reports the MEAN gain of each destination over his own play, paired dice (the same trial
numbers), no maximum: unbiased. Destinations from the experts' level-5+ traces when standing still: girder 5 x 168 (84% of their
top-girder waiting, right of Kong), girder 4 x 176, girder 3 x 176; held 5 s then his play, to the end of the board. Moments with
at most --maxleft rivets left (the experts wait most with 1-4 left). Output runs/strategy_oracle2.txt/.jsonl.
Original header follows.
Matt: "It needs to be 97%." The tactical oracles showed a perfect immediate move removes 38% of level-5 deaths; the rest are decided
5-20 s earlier. This asks whether a STRATEGIC choice has value: from harvested level-5 states (native/starts/m5h, every 120 frames of
500 games, hv5), N moments over the whole board are replayed to the end of the board with new dice, his own play against macro-moves
held 5 s first (W:girder:x, then his play): take the hammer now (the available one), hold girder 3's middle, hold girder 2's middle,
stay where he is. Output: runs/strategy_oracle.txt (+ .jsonl per moment): cleared-the-board rate per move, hindsight-best vs own, and
the gain by situation (fireballs, rivets left, hammer)."""
import argparse, collections, glob, json, os, random, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats
from scenario_test import run_rows, H
FY = [240, 200, 160, 120, 80]
ap = argparse.ArgumentParser(); ap.add_argument("--n", type=int, default=300); ap.add_argument("--dice", type=int, default=8); ap.add_argument("--maxleft", type=int, default=4); ap.add_argument("--read", type=int, default=1500); ap.add_argument("--horizon", type=int, default=9000); ap.add_argument("--seed", type=int, default=7)
ap.add_argument("--batch", default="hv5"); ap.add_argument("--states", default="m5h"); ap.add_argument("--out", default="strategy_oracle2"); ap.add_argument("--minf", type=int, default=300)
a = ap.parse_args()
stats.use_starts(a.batch)
games = {g["id"]: g for g in stats.load(a.batch, inputs=True)}
moments = []
for p in glob.glob(f"{H}/native/starts/{a.states}/moments_*.txt"):
    for l in open(p):
        w = l.split()
        if len(w) < 3: continue
        gid, f = int(w[0]), int(w[1])
        if gid in games and f >= a.minf and f < games[gid]["frames"] - 60 and os.path.exists(f"{H}/native/starts/{w[2]}.sta"): moments.append((gid, f, w[2]))
random.Random(a.seed + 1).shuffle(moments); moments = moments[:a.read]
stats.ensure_ram(); grid = stats.grid_dir(); shutil.rmtree(grid, ignore_errors=True); os.makedirs(grid, exist_ok=True); os.environ["SHOW_GRID"] = grid
os.environ["DICE"] = "1"; os.environ.pop("FAST_FORCE", None)
def girder_of(y): return min(range(5), key=lambda i: abs(y - FY[i])) + 1
def hams_avail(g, f):
    out = {}
    for name in ("HAM", "LHAM"):
        t = [int(x.split("@")[1]) for x in (g.get("ham_at") or "").split() if x.startswith(name + "@")]
        out[name] = not t or t[0] > f
    return out
# phase 1: the board at each moment (one replay each, stopped at once)
os.environ["STOP_AFTER"] = "1"; os.environ["ANALYSIS_LABEL"] = "Strategic oracle, reading the boards"
rows = [(gid, f, 0, games[gid]["inp"] + f" X:{st}:{f - 24}") for gid, f, st in moments]
print(f"{len(moments)} moments from {len(set(m[0] for m in moments))} games; reading the boards", flush=True)
out = run_rows(rows, 5, prefix="r5_", full=True)
info = {}
for (gid, f, st), o in zip(moments, out):
    if not o or not o.get("take"): continue
    head = o["take"].split("|")[0]; parts = head.split(";"); me = parts[0].split(",")
    x, y = int(me[0]), int(me[1]); fires = [p for p in parts[1:] if p.startswith("f")]
    tail = o["take"].split("|"); gone = [z for z in (tail[3].split(",") if len(tail) > 3 else []) if z]; ham = int(tail[4]) if len(tail) > 4 and tail[4].lstrip("-").isdigit() else 0
    info[(gid, f)] = dict(x=x, y=y, g=girder_of(y), fires=len(fires), left=8 - len(gone), ham=ham, avail=hams_avail(games[gid], f))
moments = [m for m in moments if (m[0], m[1]) in info and info[(m[0], m[1])]["left"] <= a.maxleft][:a.n]
print(f"{len(moments)} moments with at most {a.maxleft} rivets left kept", flush=True)
# phase 2: his own play vs the destinations, to the end of the board
os.environ["STOP_AFTER"] = str(a.horizon); os.environ["ANALYSIS_LABEL"] = "Oracle 2: the experts' waiting spots vs his play, to the end of the board (level 5, 8 paired dice)"
def moves(i):
    d = {}
    for g, x, name in ((5, 168, "wait on 5, right of Kong (x 168)"), (4, 176, "wait on 4 right-middle (x 176)"), (3, 176, "wait on 3 right-middle (x 176)")):
        if not (i["g"] == g and abs(i["x"] - x) < 20): d[name] = f"W:{g}:{x}"
    return d
rows, keys = [], []
for gid, f, st in moments:
    i = info.get((gid, f))
    if not i: continue
    base = games[gid]["inp"] + f" X:{st}:{f - 24}"
    for t in range(1, a.dice + 1):
        rows.append((gid, f, 900 + t, base)); keys.append((gid, f, "own"))
        for k, w in moves(i).items(): rows.append((gid, f, 900 + t, base + " " + w)); keys.append((gid, f, k))
print(f"{len(info)} boards read; {len(rows)} replays to the end of the board", flush=True)
out = run_rows(rows, 5, prefix="r5_", full=True)
res = collections.defaultdict(lambda: collections.defaultdict(list))
for (gid, f, k), o in zip(keys, out): res[(gid, f)][k].append(o is not None and o["outcome"] in ("clear", "alive"))
vals = []
with open(f"{H}/runs/{a.out}.jsonl", "w") as fo:
    for gid, f, st in moments:
        i = info.get((gid, f)); R = res.get((gid, f))
        if not i or not R: continue
        v = dict(id=gid, f=f, **{k: i[k] for k in ("x", "y", "g", "fires", "left", "ham")}, avail=i["avail"], clear={k: sum(z) / len(z) for k, z in R.items()}); vals.append(v); fo.write(json.dumps(v) + "\n")
lines = [f"{len(vals)} level-5 moments with at most {a.maxleft} rivets left, {a.dice} paired dice, replayed to the end of the board: cleared it"]
names = sorted({k for v in vals for k in v["clear"] if k != "own"})
for k in ["own"] + names:
    xs = [v["clear"][k] for v in vals if k in v["clear"]]
    if xs: lines.append(f"  {k:36s} {100 * sum(xs) / len(xs):5.1f}%  (n={len(xs)})")
lines.append("mean gain over his play (points), paired moments; by destination:")
for k in names:
    pr = [(v["clear"][k] - v["clear"]["own"]) for v in vals if k in v["clear"]]
    if pr: lines.append(f"  {k:36s} {100 * sum(pr) / len(pr):+5.1f}  (n={len(pr)}; moments 30+ ahead {sum(1 for p in pr if p >= 0.3)}, 30+ behind {sum(1 for p in pr if p <= -0.3)})")
for key, lab in (("left", "rivets left"), ("g", "his girder"), ("fires", "fireballs"), ("ham", "hammer in hand")):
    lines.append(f"by {lab} (mean gain, n):")
    for val in sorted({v[key] for v in vals}):
        sub = [v for v in vals if v[key] == val]
        row = f"  {str(val):4s} own {100 * sum(v['clear']['own'] for v in sub) / len(sub):5.1f}%  n={len(sub):3d} "
        for k in names:
            pr = [(v["clear"][k] - v["clear"]["own"]) for v in sub if k in v["clear"]]
            if pr: row += f" | {k.split(' (')[0]} {100 * sum(pr) / len(pr):+5.1f}"
        lines.append(row)
print("\n".join(lines)); open(f"{H}/runs/{a.out}.txt", "w").write("\n".join(lines) + "\n")
