#!/usr/bin/env python3
"""strategy_oracle.py [--n 600] [--dice 3] [--horizon 9000]: the strategic oracle (2026-12-02, the rebuild's first step).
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
ap = argparse.ArgumentParser(); ap.add_argument("--n", type=int, default=600); ap.add_argument("--dice", type=int, default=3); ap.add_argument("--horizon", type=int, default=9000); ap.add_argument("--seed", type=int, default=7)
ap.add_argument("--batch", default="hv5"); ap.add_argument("--states", default="m5h"); ap.add_argument("--out", default="strategy_oracle"); ap.add_argument("--minf", type=int, default=300)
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
random.Random(a.seed).shuffle(moments); moments = moments[:a.n]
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
# phase 2: his own play vs the macro-moves, to the end of the board
os.environ["STOP_AFTER"] = str(a.horizon); os.environ["ANALYSIS_LABEL"] = "Strategic oracle: macro-moves vs his play to the end of the board (level 5)"
def moves(i):
    d = {"stay": f"W:{i['g']}:{i['x']}", "hold girder 3 middle": "W:3:128", "hold girder 2 middle": "W:2:128"}
    if i["ham"] == 0:
        if i["avail"]["HAM"]: d["take the hammer (mid)"] = "W:4:124"
        if i["avail"]["LHAM"]: d["take the hammer (left)"] = "W:3:30"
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
lines = [f"{len(vals)} level-5 moments (every 120 frames of ordinary games, frame >= {a.minf}), {a.dice} dice, replayed to the end of the board: cleared it"]
for k in ("own", "stay", "hold girder 3 middle", "hold girder 2 middle", "take the hammer (mid)", "take the hammer (left)"):
    xs = [v["clear"][k] for v in vals if k in v["clear"]]
    if xs: lines.append(f"  {k:24s} {100 * sum(xs) / len(xs):5.1f}%  (n={len(xs)})")
best = lambda v: max(v["clear"][k] for k in v["clear"] if k != "own")
gain = [(best(v) - v["clear"]["own"], v) for v in vals]
lines.append(f"hindsight: best macro-move every time {100 * sum(max(v['clear'].values()) for v in vals) / len(vals):.1f}% vs his play {100 * sum(v['clear']['own'] for v in vals) / len(vals):.1f}%")
lines.append(f"moments where some macro-move beats his play by 30+ points: {sum(1 for g_, v in gain if g_ >= 0.3)} ({100 * sum(1 for g_, v in gain if g_ >= 0.3) / len(gain):.1f}%); by 50+: {sum(1 for g_, v in gain if g_ >= 0.5)}; his play beats every macro-move by 30+: {sum(1 for g_, v in gain if g_ <= -0.3)}")
def by(label, keyf):
    d = collections.defaultdict(list)
    for g_, v in gain: d[keyf(v)].append((g_, v["clear"]["own"]))
    lines.append(label)
    for k in sorted(d): lines.append(f"  {str(k):28s} own {100 * sum(o for _, o in d[k]) / len(d[k]):5.1f}%  best-move gain {100 * sum(g for g, _ in d[k]) / len(d[k]):+5.1f}  n={len(d[k])}")
by("by fireballs on the board:", lambda v: v["fires"])
by("by rivets left:", lambda v: v["left"])
by("by hammer (holding / available):", lambda v: ("holding" if v["ham"] else "none") + " / " + ("+".join(n for n in ("HAM", "LHAM") if v["avail"][n]) or "gone"))
by("by his girder:", lambda v: v["g"])
# which move wins most often when something beats own by 30+
w = collections.Counter(max((k for k in v["clear"] if k != "own"), key=lambda k: v["clear"][k]) for g_, v in gain if g_ >= 0.3)
lines.append("the winning macro-move at the 30+ moments: " + ", ".join(f"{k} {n}" for k, n in w.most_common()))
print("\n".join(lines)); open(f"{H}/runs/{a.out}.txt", "w").write("\n".join(lines) + "\n")
