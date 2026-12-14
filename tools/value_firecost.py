#!/usr/bin/env python3
"""value_firecost.py BATCH --states m2 [--dice 10]: the real net of the value map's overrides. value_model2.py writes the moments
where it would fire (runs/BATCH/fires.jsonl, out-of-sample score >= 0.7, cheap moves). The fires on fully labelled moments carry
their real gain already; the fires on unlabelled (his play lived every stage-1 die) moments are replayed here with his own play and
the model's move, DICE new dice each, so the cost of a false fire is measured, not assumed. Output: runs/BATCH/firecost.txt."""
import argparse, collections, json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats
from scenario_test import run_rows, H
L, R, U, D, J = 1, 2, 4, 8, 16
ACTIONS = {"left": f"S:{L}:45:x", "right": f"S:{R}:45:x", "up": f"S:{U}:45:x", "down": f"S:{D}:45:x", "jump left": f"S:{J | L}:46:x", "jump right": f"S:{J | R}:46:x"}
ap = argparse.ArgumentParser(); ap.add_argument("batch"); ap.add_argument("--states", default="m2"); ap.add_argument("--dice", type=int, default=10)
a = ap.parse_args()
stats.use_starts(a.batch)
stats.ensure_ram(); grid = stats.grid_dir(); shutil.rmtree(grid, ignore_errors=True); os.makedirs(grid, exist_ok=True); os.environ["SHOW_GRID"] = grid
os.environ["STOP_AFTER"] = "360"; os.environ["DICE"] = "1"; os.environ["ANALYSIS_LABEL"] = "Value map: the real cost of its false fires"; os.environ.pop("FAST_FORCE", None)
games = {g["id"]: g for g in stats.load(a.batch, inputs=True)}
fires = [json.loads(l) for l in open(f"{H}/runs/{a.batch}/fires.jsonl")]
unl = [v for v in fires if not v["labelled"]]
rows, keys = [], []
for v in unl:
    base = games[v["id"]]["inp"] + f" X:{a.states}/{v['id']}_{v['f'] - 24}:{v['f'] - 24}"
    for t in range(1, a.dice + 1):
        rows.append((v["id"], v["f"], 200 + t, base)); keys.append((v["id"], v["f"], "own"))
        rows.append((v["id"], v["f"], 200 + t, base + " " + ACTIONS[v["alt"]])); keys.append((v["id"], v["f"], "alt"))
print(f"{len(fires)} fires, {len(unl)} on unlabelled moments; {len(rows)} replays", flush=True)
out = run_rows(rows, 1, prefix="r1_", full=True)
res = collections.defaultdict(list)
for k, o in zip(keys, out): res[k].append(o is not None and o["outcome"] in ("clear", "alive"))
lines = []; tot = collections.defaultdict(lambda: [0, 0.0])
for v in fires:
    if v["labelled"]: g = v["gain"]
    else: g = sum(res[(v["id"], v["f"], "alt")]) / a.dice - sum(res[(v["id"], v["f"], "own")]) / a.dice
    tot[v["alt"]][0] += 1; tot[v["alt"]][1] += g; tot["all"][0] += 1; tot["all"][1] += g
own_u = sum(sum(res[(v["id"], v["f"], "own")]) for v in unl) / max(1, len(unl) * a.dice); alt_u = sum(sum(res[(v["id"], v["f"], "alt")]) for v in unl) / max(1, len(unl) * a.dice)
lines.append(f"false fires measured ({len(unl)}, {a.dice} dice): his own play {100 * own_u:.1f}%, the model's move {100 * alt_u:.1f}% -> real cost {100 * (alt_u - own_u):+.1f} points per false fire (was assumed about -4.5)")
for k in ["all"] + list(ACTIONS):
    if tot[k][0]: lines.append(f"  {k:11s} {tot[k][0]:4d} fires, real net {100 * tot[k][1] / tot[k][0]:+.1f} points per fire, {100 * tot[k][1]:+.0f} points in all")
lines.append(f"over the 19,999 labelled moments that is {100 * tot['all'][1] / 19999:+.3f} points of survival per moment (hindsight ceiling +0.576)")
print("\n".join(lines)); open(f"{H}/runs/{a.batch}/firecost.txt", "w").write("\n".join(lines) + "\n")
