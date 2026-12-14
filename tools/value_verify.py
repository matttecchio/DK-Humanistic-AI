#!/usr/bin/env python3
"""value_verify.py BATCH [--dice 10] [--control 100]: are the value map's "big gaps" real? The labels (value_labels.py, 2 dice) show
the best alternative beating his own play by 50+ points at a few percent of moments, but a best-of-six over 2-dice estimates is
biased upward by luck. Every such moment is replayed again with DICE new dice for his own play and for that alternative, and so are
CONTROL random moments where the labels showed no gap. Output: runs/BATCH/verify.txt: the gap that survives, and the control's."""
import argparse, collections, json, os, random, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats
from scenario_test import run_rows, H
L, R, U, D, J = 1, 2, 4, 8, 16
ACTIONS = {"left": f"S:{L}:45:x", "right": f"S:{R}:45:x", "up": f"S:{U}:45:x", "down": f"S:{D}:45:x", "jump left": f"S:{J | L}:46:x", "jump right": f"S:{J | R}:46:x"}
ap = argparse.ArgumentParser(); ap.add_argument("batch"); ap.add_argument("--dice", type=int, default=10); ap.add_argument("--control", type=int, default=100); ap.add_argument("--states", default="m")
a = ap.parse_args()
stats.use_starts(a.batch)
stats.ensure_ram(); grid = stats.grid_dir(); shutil.rmtree(grid, ignore_errors=True); os.makedirs(grid, exist_ok=True); os.environ["SHOW_GRID"] = grid
os.environ["STOP_AFTER"] = "360"; os.environ["DICE"] = "1"; os.environ.setdefault("ANALYSIS_LABEL", "Value-map check")
os.environ.pop("FAST_FORCE", None)
games = {g["id"]: g for g in stats.load(a.batch, inputs=True)}
labels = [json.loads(l) for l in open(f"{H}/runs/{a.batch}/labels.jsonl")]
def best_alt(v): return max(ACTIONS, key=lambda k: v["acts"].get(k, 0))
gap = [v for v in labels if v["acts"][best_alt(v)] - v["acts"]["own"] >= 0.5]
flat = [v for v in labels if v["acts"][best_alt(v)] - v["acts"]["own"] <= 0]
random.Random(2).shuffle(flat); flat = flat[:a.control]
rows, keys = [], []
for grp, vs in (("gap", gap), ("control", flat)):
    for v in vs:
        alt = best_alt(v); base = games[v["id"]]["inp"] + f" X:{a.states}/{v['id']}_{v['f'] - 24}:{v['f'] - 24}"
        for t in range(1, a.dice + 1):
            rows.append((v["id"], v["f"], 100 + t, base)); keys.append((grp, v["id"], v["f"], "own"))
            rows.append((v["id"], v["f"], 100 + t, base + " " + ACTIONS[alt])); keys.append((grp, v["id"], v["f"], "alt"))
print(f"{len(gap)} gap moments, {len(flat)} control moments; {len(rows)} replays", flush=True)
out = run_rows(rows, 1, prefix="r1_", full=True)
res = collections.defaultdict(list)
for k, o in zip(keys, out): res[k].append(o is not None and o["outcome"] in ("clear", "alive"))
lines = []
for grp, vs in (("gap", gap), ("control", flat)):
    own = [sum(res[(grp, v["id"], v["f"], "own")]) / a.dice for v in vs]; alt = [sum(res[(grp, v["id"], v["f"], "alt")]) / a.dice for v in vs]
    d = [b - o for o, b in zip(own, alt)]
    lines.append(f"{grp} ({len(vs)} moments, {a.dice} dice): his own play {100 * sum(own) / max(1, len(own)):.1f}%, the labelled best alternative {100 * sum(alt) / max(1, len(alt)):.1f}%; "
                 f"the alternative still ahead by 30+ points at {sum(x >= 0.3 for x in d)} moments, behind by 30+ at {sum(x <= -0.3 for x in d)}")
    if grp == "gap":
        for v, o, b in sorted(zip(vs, own, alt), key=lambda t: t[1] - t[2])[:12]:
            lines.append(f"   game {v['id']} frame {v['f']}: own {100 * o:.0f}% -> {best_alt(v)} {100 * b:.0f}%  board: {v['take'][:60]}")
print("\n".join(lines)); open(f"{H}/runs/{a.batch}/verify.txt", "w").write("\n".join(lines) + "\n")
