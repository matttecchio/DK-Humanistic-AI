#!/usr/bin/env python3
"""position_oracle.py [--n 600] [--dice 6] [--horizon 1200]: the positioning oracle (2026-11-30, the 95% programme's last lever).
At CALM moments (harvested states of hv2/hv3 that were not danger-hinted and where his play lived every stage-1 die), his own play
is replayed for HORIZON frames (20 s) against four destinations held for 5 s first (W:girder:x, then his play): the far side of his
girder, the middle of the girder above, the middle of the girder below, and standing where he is. DICE new dice each. If some
destination beats his own play by a margin at a recognisable kind of moment, positioning is a lever; if none does, it isn't.
Output: runs/position_oracle.txt (+ per-moment .jsonl)."""
import argparse, collections, json, os, random, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats
from scenario_test import run_rows, H
FY = [240, 200, 160, 120, 80]
ap = argparse.ArgumentParser(); ap.add_argument("--n", type=int, default=600); ap.add_argument("--dice", type=int, default=6); ap.add_argument("--horizon", type=int, default=1200); ap.add_argument("--seed", type=int, default=5); ap.add_argument("--batches", default="hv2:m2,hv3:m3", help="batch:statesdir pairs"); ap.add_argument("--out", default="position_oracle"); ap.add_argument("--allow_hinted", action="store_true", help="also moments his futures flagged, if his play lived every stage-1 die (level 5: only hinted moments were labelled)")
a = ap.parse_args()
moments = []
BATCHES = [tuple(x.split(":")) for x in a.batches.split(",")]
for b, sdir in BATCHES:
    for l in open(f"{H}/runs/{b}/labels2.jsonl"):
        r = json.loads(l)
        if (not r.get("hinted") or a.allow_hinted) and "acts" not in r and r.get("own1", 0) >= 1.0: moments.append((b, sdir, r))
random.Random(a.seed).shuffle(moments); moments = moments[:a.n]
games = {}
for b, sdir in BATCHES:
    stats.use_starts(b)
    for g in stats.load(b, inputs=True): games[(b, g["id"])] = g
stats.ensure_ram(); grid = stats.grid_dir(); shutil.rmtree(grid, ignore_errors=True); os.makedirs(grid, exist_ok=True); os.environ["SHOW_GRID"] = grid
os.environ["STOP_AFTER"] = str(a.horizon); os.environ["DICE"] = "1"; os.environ["ANALYSIS_LABEL"] = "Positioning oracle: destinations vs his play, 20 s"; os.environ.pop("FAST_FORCE", None)
def girder_of(y): return min(range(5), key=lambda i: abs(y - FY[i])) + 1
def dests(take):
    head = take.split("|")[0].split(";")[0].split(","); mx, my = int(head[0]), int(head[1]); g = girder_of(my)
    d = {"far side": f"W:{g}:{40 if mx >= 128 else 200}", "stay": f"W:{g}:{mx}"}
    if g < 5: d["girder above, middle"] = f"W:{g + 1}:128"
    if g > 2: d["girder below, middle"] = f"W:{g - 1}:128"
    return d, g, mx
rows, keys = [], []
for b, sdir, r in moments:
    f0 = r["f"] - 24; base = games[(b, r["id"])]["inp"] + f" X:{sdir}/{r['id']}_{f0}:{f0}"
    d, g, mx = dests(r["take"])
    for t in range(1, a.dice + 1):
        rows.append((r["id"], r["f"], 900 + t, base)); keys.append((b, r["id"], r["f"], "own"))
        for k, w in d.items(): rows.append((r["id"], r["f"], 900 + t, base + " " + w)); keys.append((b, r["id"], r["f"], k))
print(f"{len(moments)} calm moments, {len(rows)} replays of {a.horizon / 60:.0f} s", flush=True)
out = run_rows(rows, 1, prefix="r1_", full=True)
res = collections.defaultdict(lambda: collections.defaultdict(list))
for (b, gid, f, k), o in zip(keys, out): res[(b, gid, f)][k].append(o is not None and o["outcome"] in ("clear", "alive"))
with open(f"{H}/runs/{a.out}.jsonl", "w") as fo:
    for b, sdir, r in moments:
        d, g, mx = dests(r["take"]); R = res[(b, r["id"], r["f"])]
        fo.write(json.dumps({"id": r["id"], "f": r["f"], "take": r["take"], "girder": g, "x": mx, "surv": {k: sum(v) / len(v) for k, v in R.items()}}) + "\n")
vals = [json.loads(l) for l in open(f"{H}/runs/{a.out}.jsonl")]
lines = [f"{len(vals)} calm moments, {a.dice} dice, {a.horizon / 60:.0f} s: survival (alive or cleared at the horizon)"]
for k in ("own", "stay", "far side", "girder above, middle", "girder below, middle"):
    xs = [v["surv"][k] for v in vals if k in v["surv"]]
    if xs: lines.append(f"  {k:22s} {100 * sum(xs) / len(xs):5.1f}%  (n={len(xs)})")
gain = [(max(v["surv"][k] for k in v["surv"] if k != "own") - v["surv"]["own"], v) for v in vals]
lines.append(f"moments where some destination beats his play by 30+ points: {sum(1 for g_, v in gain if g_ >= 0.3)} ({100 * sum(1 for g_, v in gain if g_ >= 0.3) / max(1, len(gain)):.1f}%); by 50+: {sum(1 for g_, v in gain if g_ >= 0.5)}")
lines.append(f"hindsight: best destination every time {100 * sum(max(v['surv'].values()) for v in vals) / max(1, len(vals)):.1f}% vs his play {100 * sum(v['surv']['own'] for v in vals) / max(1, len(vals)):.1f}%")
by = collections.defaultdict(list)
for g_, v in gain: by[(v["girder"], "left" if v["x"] < 72 else "middle" if v["x"] < 184 else "right")].append(g_)
lines.append("by where he stood (mean gain of the best destination over his play, points; n):")
for k in sorted(by): lines.append(f"  girder {k[0]} {k[1]:6s} {100 * sum(by[k]) / len(by[k]):+5.1f}  n={len(by[k])}")
print("\n".join(lines)); open(f"{H}/runs/{a.out}.txt", "w").write("\n".join(lines) + "\n")
