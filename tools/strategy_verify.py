#!/usr/bin/env python3
"""strategy_verify.py [--dice 8] [--gain 0.3] [--controls 100]: is the strategic oracle's hindsight gain real? A best-of-five over
3-dice estimates is biased up by luck (the level-1 value map's was, partly). The moments runs/strategy_oracle.jsonl flagged (some
macro-move beat his play by --gain or more) are replayed again with --dice new dice each, his own play and that move, to the end of
the board; plus --controls flat moments (no move within 0.1 of his play). Output: runs/strategy_verify.txt."""
import argparse, collections, json, os, random, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats
from scenario_test import run_rows, H
ap = argparse.ArgumentParser(); ap.add_argument("--dice", type=int, default=8); ap.add_argument("--gain", type=float, default=0.3); ap.add_argument("--controls", type=int, default=100); ap.add_argument("--horizon", type=int, default=9000)
ap.add_argument("--batch", default="hv5"); ap.add_argument("--states", default="m5h"); ap.add_argument("--src", default="strategy_oracle"); ap.add_argument("--out", default="strategy_verify"); ap.add_argument("--seed", type=int, default=11)
a = ap.parse_args()
stats.use_starts(a.batch)
games = {g["id"]: g for g in stats.load(a.batch, inputs=True)}
MOVES = {"stay": None, "hold girder 3 middle": "W:3:128", "hold girder 2 middle": "W:2:128", "take the hammer (mid)": "W:4:124", "take the hammer (left)": "W:3:30"}
vals = [json.loads(l) for l in open(f"{H}/runs/{a.src}.jsonl")]
flagged, flat = [], []
for v in vals:
    alts = {k: s for k, s in v["clear"].items() if k != "own"}
    best = max(alts, key=alts.get); gain = alts[best] - v["clear"]["own"]
    if gain >= a.gain: flagged.append((v, best))
    elif max(abs(s - v["clear"]["own"]) for s in alts.values()) <= 0.1: flat.append((v, best))
random.Random(a.seed).shuffle(flat); flat = flat[:a.controls]
stats.ensure_ram(); grid = stats.grid_dir(); shutil.rmtree(grid, ignore_errors=True); os.makedirs(grid, exist_ok=True); os.environ["SHOW_GRID"] = grid
os.environ["DICE"] = "1"; os.environ.pop("FAST_FORCE", None); os.environ["STOP_AFTER"] = str(a.horizon); os.environ["ANALYSIS_LABEL"] = "Strategic oracle, verification: the flagged moments again with more dice"
rows, keys = [], []
for grp, lst in (("flagged", flagged), ("control", flat)):
    for v, best in lst:
        gid, f = v["id"], v["f"]; base = games[gid]["inp"] + f" X:{a.states}/{gid}_{f - 24}:{f - 24}"
        mv = MOVES[best] or f"W:{v['g']}:{v['x']}"
        for t in range(1, a.dice + 1):
            rows.append((gid, f, 700 + t, base)); keys.append((grp, gid, f, "own"))
            rows.append((gid, f, 700 + t, base + " " + mv)); keys.append((grp, gid, f, "best"))
print(f"{len(flagged)} flagged moments, {len(flat)} controls; {len(rows)} replays to the end of the board", flush=True)
out = run_rows(rows, 5, prefix="r5_", full=True)
res = collections.defaultdict(lambda: collections.defaultdict(list))
for (grp, gid, f, k), o in zip(keys, out): res[(grp, gid, f)][k].append(o is not None and o["outcome"] in ("clear", "alive"))
lines = []
for grp in ("flagged", "control"):
    ms = [(k, r) for k, r in res.items() if k[0] == grp]
    if not ms: continue
    own = sum(sum(r["own"]) / len(r["own"]) for _, r in ms) / len(ms); best = sum(sum(r["best"]) / len(r["best"]) for _, r in ms) / len(ms)
    ahead = sum(1 for _, r in ms if sum(r["best"]) / len(r["best"]) - sum(r["own"]) / len(r["own"]) >= 0.3); behind = sum(1 for _, r in ms if sum(r["own"]) / len(r["own"]) - sum(r["best"]) / len(r["best"]) >= 0.3)
    lines.append(f"{grp:8s} {len(ms)} moments, {a.dice} dice: his own play {100 * own:.1f}%, the oracle's move {100 * best:.1f}%; the move still 30+ ahead at {ahead}, behind at {behind}")
# the real hindsight gain over all 600: flagged moments take the verified gain, the rest 0
if flagged:
    fl = [(k, r) for k, r in res.items() if k[0] == "flagged"]
    g = sum(sum(r["best"]) / len(r["best"]) - sum(r["own"]) / len(r["own"]) for _, r in fl)
    lines.append(f"verified hindsight gain over the oracle's {len(vals)} moments: {100 * g / len(vals):+.1f} points (the oracle claimed {100 * sum(max(v['clear'].values()) - v['clear']['own'] for v in vals) / len(vals):+.1f})")
by = collections.defaultdict(list)
for (grp, gid, f), r in res.items():
    if grp != "flagged": continue
    v = next(v for v in vals if v["id"] == gid and v["f"] == f); alts = {k: s for k, s in v["clear"].items() if k != "own"}
    by[max(alts, key=alts.get)].append(sum(r["best"]) / len(r["best"]) - sum(r["own"]) / len(r["own"]))
lines.append("verified gain by the oracle's move: " + ", ".join(f"{k} {100 * sum(x) / len(x):+.0f} (n={len(x)})" for k, x in sorted(by.items(), key=lambda kv: -len(kv[1]))))
print("\n".join(lines)); open(f"{H}/runs/{a.out}.txt", "w").write("\n".join(lines) + "\n")
