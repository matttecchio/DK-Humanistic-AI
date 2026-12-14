#!/usr/bin/env python3
"""value_labels.py HARVEST_BATCH [--n 4000] [--dice 2] [--out runs/BATCH/labels.jsonl]
The value map's labels (2026-11-26, Matt: "we need a new lever"): from the states saved during HARVEST_BATCH (native/starts/m,
moments files "id frame name"), N moments are replayed from their saved state with his own play and with each single action forced
(left, right, up, down, jump left, jump right; 45 frames, then his own play), DICE new dice each, stopped 6 s after the moment. The
24 frames before the moment are his recorded presses (the state is saved 24 frames ahead), so his view of the board is warm.
Output: one JSON line per moment: id, frame, the board at the moment ("take"), and each action's survival."""
import argparse, collections, glob, json, os, random, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats
from scenario_test import run_rows, H
L, R, U, D, J = 1, 2, 4, 8, 16
ACTIONS = {"own": None, "left": f"S:{L}:45:x", "right": f"S:{R}:45:x", "up": f"S:{U}:45:x", "down": f"S:{D}:45:x", "jump left": f"S:{J | L}:46:x", "jump right": f"S:{J | R}:46:x"}
ap = argparse.ArgumentParser(); ap.add_argument("batch"); ap.add_argument("--n", type=int, default=4000); ap.add_argument("--dice", type=int, default=2); ap.add_argument("--seed", type=int, default=1); ap.add_argument("--out"); ap.add_argument("--states", default="m")
a = ap.parse_args()
out_path = a.out or f"{H}/runs/{a.batch}/labels.jsonl"
stats.use_starts(a.batch)
stats.ensure_ram(); grid = stats.grid_dir(); shutil.rmtree(grid, ignore_errors=True); os.makedirs(grid, exist_ok=True); os.environ["SHOW_GRID"] = grid
os.environ["STOP_AFTER"] = "360"; os.environ["DICE"] = "1"; os.environ.setdefault("ANALYSIS_LABEL", "Value-map labels")
os.environ.pop("FAST_FORCE", None)   # (the state replays are short already; the forced 24 frames must be played exactly)
games = {g["id"]: g for g in stats.load(a.batch, inputs=True)}
moments = []
for p in glob.glob(f"{H}/native/starts/{a.states}/moments_*.txt"):
    for l in open(p):
        try: gid, f, name = l.split(); gid, f = int(gid), int(f)
        except ValueError: continue
        if gid in games and f + 30 < games[gid]["frames"] and os.path.exists(f"{H}/native/starts/{name}.sta"): moments.append((gid, f, name))
random.Random(a.seed).shuffle(moments); moments = moments[:a.n]
rows, keys = [], []
for gid, f, name in moments:
    for t in range(1, a.dice + 1):
        for act, sq in ACTIONS.items():
            rows.append((gid, f, t, games[gid]["inp"] + f" X:{name}:{f - 24}" + (f" {sq}" if sq else ""))); keys.append((gid, f, act))
print(f"{len(moments)} moments from {len(set(g for g, _, _ in moments))} games; {len(rows)} replays", flush=True)
out = run_rows(rows, 1, prefix="r1_", full=True)
res = collections.defaultdict(lambda: {"take": None, "acts": collections.defaultdict(list)})
for (gid, f, act), o in zip(keys, out):
    r = res[(gid, f)]
    if o is not None and o.get("take") and not r["take"]: r["take"] = o["take"]
    r["acts"][act].append(o is not None and o["outcome"] in ("clear", "alive"))
with open(out_path, "w") as fo:
    for (gid, f, name) in moments:
        r = res[(gid, f)]
        if not r["take"]: continue
        fo.write(json.dumps({"id": gid, "f": f, "take": r["take"], "died_in_game": games[gid]["outcome"] != "clear", "acts": {k: sum(v) / len(v) for k, v in r["acts"].items()}}) + "\n")
vals = [json.loads(l) for l in open(out_path)]
print(f"{len(vals)} moments labelled -> {out_path}")
for act in ACTIONS: print(f"  {act:11s} mean survival {100 * sum(v['acts'].get(act, 0) for v in vals) / max(1, len(vals)):.1f}%")
best_gain = [max(v["acts"].values()) - v["acts"]["own"] for v in vals if "own" in v["acts"]]
print(f"  the best action beats his own by 50+ points in {sum(g >= 0.5 for g in best_gain)} moments, by 25+ in {sum(g >= 0.25 for g in best_gain)}")
