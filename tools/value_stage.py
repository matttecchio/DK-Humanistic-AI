#!/usr/bin/env python3
"""value_stage.py HARVEST_BATCH --states m2 [--n 20000] [--dice1 3] [--dice2 10]
The value map's labels in two stages (2026-11-26; the pilot's flat 2-dice labels wasted most replays on moments where every move
lives). Stage 1: N moments (all the danger-hinted ones first, then regular samples) replayed from their saved state with his own play
only, DICE1 new dice, stopped 6 s on: where his play is weak (lost at least one die) is the candidate set. Stage 2: every candidate
replayed with his own play and each of the six single actions (left, right, up, down, jump left, jump right; 45 frames then his own
play), DICE2 new dice. Output runs/BATCH/labels2.jsonl: one line per stage-1 moment: id, f, take, hinted, own1 (stage-1 survival) and,
for candidates, acts (10-dice survival per action). Progress on the dashboard."""
import argparse, collections, glob, json, os, random, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats
from scenario_test import run_rows, H
L, R, U, D, J = 1, 2, 4, 8, 16
ACTIONS = {"left": f"S:{L}:45:x", "right": f"S:{R}:45:x", "up": f"S:{U}:45:x", "down": f"S:{D}:45:x", "jump left": f"S:{J | L}:46:x", "jump right": f"S:{J | R}:46:x"}
ap = argparse.ArgumentParser(); ap.add_argument("batch"); ap.add_argument("--states", default="m2"); ap.add_argument("--n", type=int, default=20000); ap.add_argument("--dice1", type=int, default=3); ap.add_argument("--dice2", type=int, default=10); ap.add_argument("--seed", type=int, default=1)
a = ap.parse_args()
out_path = f"{H}/runs/{a.batch}/labels2.jsonl"
stats.use_starts(a.batch)
stats.ensure_ram(); grid = stats.grid_dir(); shutil.rmtree(grid, ignore_errors=True); os.makedirs(grid, exist_ok=True); os.environ["SHOW_GRID"] = grid
os.environ["STOP_AFTER"] = "360"; os.environ["DICE"] = "1"; os.environ.pop("FAST_FORCE", None)
games = {g["id"]: g for g in stats.load(a.batch, inputs=True)}
every = int(os.environ.get("HARVEST_EVERY", "120"))
moments = []
for p in glob.glob(f"{H}/native/starts/{a.states}/moments_*.txt"):
    for l in open(p):
        try: gid, f, name = l.split(); gid, f = int(gid), int(f)
        except ValueError: continue
        if gid in games and f + 30 < games[gid]["frames"] and os.path.exists(f"{H}/native/starts/{name}.sta"): moments.append((gid, f, name, (f - 24) % every != 0))
rnd = random.Random(a.seed); rnd.shuffle(moments)
hinted = [m for m in moments if m[3]]; regular = [m for m in moments if not m[3]]
moments = (hinted + regular)[:a.n]
print(f"{len(hinted)} danger-hinted and {len(regular)} regular moments harvested; stage 1 takes {len(moments)} ({sum(m[3] for m in moments)} hinted)", flush=True)
# stage 1: his own play, dice1 each
os.environ["ANALYSIS_LABEL"] = "Value map, stage 1: where his own play is weak"
rows, keys = [], []
for gid, f, name, h in moments:
    for t in range(1, a.dice1 + 1):
        rows.append((gid, f, t, games[gid]["inp"] + f" X:{name}:{f - 24}")); keys.append((gid, f))
out = run_rows(rows, 1, prefix="r1_", full=True)
own1 = collections.defaultdict(list); take = {}
for (gid, f), o in zip(keys, out):
    own1[(gid, f)].append(o is not None and o["outcome"] in ("clear", "alive"))
    if o is not None and o.get("take"): take[(gid, f)] = o["take"]
cands = [m for m in moments if sum(own1[(m[0], m[1])]) < a.dice1]
print(f"stage 1 done: his play lost at least one die at {len(cands)} of {len(moments)} moments ({100 * len(cands) / max(1, len(moments)):.1f}%)", flush=True)
# stage 2: the candidates, own + 6 actions, dice2 each
os.environ["ANALYSIS_LABEL"] = "Value map, stage 2: every move on the weak moments"
rows, keys = [], []
for gid, f, name, h in cands:
    base = games[gid]["inp"] + f" X:{name}:{f - 24}"
    for t in range(1, a.dice2 + 1):
        rows.append((gid, f, 100 + t, base)); keys.append((gid, f, "own"))
        for act, sq in ACTIONS.items():
            rows.append((gid, f, 100 + t, base + " " + sq)); keys.append((gid, f, act))
print(f"stage 2: {len(rows)} replays", flush=True)
out = run_rows(rows, 1, prefix="r1_", full=True)
acts = collections.defaultdict(lambda: collections.defaultdict(list))
for (gid, f, act), o in zip(keys, out): acts[(gid, f)][act].append(o is not None and o["outcome"] in ("clear", "alive"))
with open(out_path, "w") as fo:
    for gid, f, name, h in moments:
        if (gid, f) not in take: continue
        rec = {"id": gid, "f": f, "take": take[(gid, f)], "hinted": h, "died_in_game": games[gid]["outcome"] != "clear", "own1": sum(own1[(gid, f)]) / a.dice1}
        if (gid, f) in acts: rec["acts"] = {k: sum(v) / len(v) for k, v in acts[(gid, f)].items()}
        fo.write(json.dumps(rec) + "\n")
vals = [json.loads(l) for l in open(out_path)]; c2 = [v for v in vals if "acts" in v]
print(f"{len(vals)} moments -> {out_path}; {len(c2)} with full labels")
if c2:
    print(f"  on the weak moments (10 dice): his own play {100 * sum(v['acts']['own'] for v in c2) / len(c2):.1f}%, the best alternative {100 * sum(max(v['acts'][k] for k in ACTIONS) for v in c2) / len(c2):.1f}%")
    print(f"  an alternative ahead by 30+ points at {sum(1 for v in c2 if max(v['acts'][k] for k in ACTIONS) - v['acts']['own'] >= 0.3)} moments, by 50+ at {sum(1 for v in c2 if max(v['acts'][k] for k in ACTIONS) - v['acts']['own'] >= 0.5)}")
    best = collections.Counter(max(ACTIONS, key=lambda k: v['acts'][k]) for v in c2 if max(v['acts'][k] for k in ACTIONS) - v['acts']['own'] >= 0.3)
    print("  the winning alternative where one is 30+ ahead: " + ", ".join(f"{k} {n}" for k, n in best.most_common()))
