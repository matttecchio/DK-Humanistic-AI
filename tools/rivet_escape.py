#!/usr/bin/env python3
"""rivet_escape.py BATCH [--deaths 60] [--backs 30,90,180,360] [--dice 4] [--seed 1] [--limit N]
How far before each rivet death was it still escapable? (2026-11-21: fireballs are slow and his lag is small, so are his deaths
decided in the last half-second, or seconds earlier by where he stood?) From BACK frames before each fireball death:
  - his own play with new dice (DICE: the board exactly as it is, the game's random number changed: a takeover reshuffles the
    game's luck anyway, so this is the fair control), DICE times;
  - every short sequence (each of 7 moves held 45 frames; each pair of moves, 20 then 30 frames), then he plays on himself.
The game stops 6 s after the takeover (STOP_AFTER). Stage 2: the sequences that lived get DICE more dice each; a death is
"escapable at BACK" when some sequence lives in all but one of them while his own play mostly dies.
Results: runs/BATCH/escape.json, and a summary by how far back, and by rivets left."""
import argparse, collections, itertools, json, os, random, shutil, sys
os.environ.setdefault("FAST_FORCE", "600")   # (the fast replay: thinking only from 10 s before the takeover; checked the same player on 200 takeovers)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats
from scenario_test import run_rows, H
L, R, U, D, J = 1, 2, 4, 8, 16
MOVES = {"left": L, "right": R, "up": U, "down": D, "jump left": J | L, "jump right": J | R, "still": 0}
ap = argparse.ArgumentParser(); ap.add_argument("batch"); ap.add_argument("--deaths", type=int, default=60); ap.add_argument("--backs", default="30,90,180,360")
ap.add_argument("--dice", type=int, default=4); ap.add_argument("--seed", type=int, default=1); ap.add_argument("--limit", type=int, help="only this many sequences (a smoke test)")
ap.add_argument("--workers", type=int, default=8); ap.add_argument("--ids", help="these deaths instead of a sample")
a = ap.parse_args()
STOP = 360
stats.use_starts(a.batch)
stats.ensure_ram(); grid = stats.grid_dir(); shutil.rmtree(grid, ignore_errors=True); os.makedirs(grid, exist_ok=True); os.environ["SHOW_GRID"] = grid
os.environ["STOP_AFTER"] = str(STOP); os.environ["DICE"] = "1"; os.environ.setdefault("ANALYSIS_LABEL", "Escape measurement")
games = {g["id"]: g for g in stats.load(a.batch, inputs=True)}
deaths = [g for g in games.values() if g["outcome"] != "clear" and g.get("cause") == "fireball"]
if a.ids: deaths = [games[int(i)] for i in a.ids.split(",")]
else: random.Random(a.seed).shuffle(deaths); deaths = deaths[:a.deaths]
backs = [int(b) for b in a.backs.split(",")]
seqs = [(f"{n} 45", f"S:{m}:{46 if m & J else 45}:x") for n, m in MOVES.items()]
seqs += [(f"{n1}, then {n2}", f"S:{m1}:{46 if m1 & J else 20},{m2}:{46 if m2 & J else 30}:x") for (n1, m1), (n2, m2) in itertools.product(MOVES.items(), repeat=2)]
if a.limit: seqs = seqs[:a.limit]

def lives(o, take):
    return o is not None and (o["outcome"] in ("clear", "alive") or o["frames"] >= take + STOP)

# stage 1: own play (DICE new dice), every sequence once (one new dice, the same one for every sequence at that moment)
rows, keys = [], []
for g in deaths:
    for back in backs:
        take = g["frames"] - back
        if take < 10: continue
        for t in range(1, a.dice + 1): rows.append((g["id"], take, t, g["inp"])); keys.append((g["id"], back, "own", t))
        for name, sq in seqs: rows.append((g["id"], take, 1, g["inp"] + " " + sq)); keys.append((g["id"], back, name, 1))
print(f"stage 1: {len(deaths)} deaths, {len(rows)} tries", flush=True)
out = run_rows(rows, 1, prefix="r1_", full=True, workers=a.workers)
res = collections.defaultdict(lambda: {"own": [], "seq": collections.defaultdict(list), "take": None})
for (gid, back, name, t), o in zip(keys, out):
    take = games[gid]["frames"] - back
    if o is not None and o.get("take") and not res[(gid, back)]["take"]: res[(gid, back)]["take"] = o["take"]   # (the board at the takeover: Mario, fireballs, headings)
    if name == "own": res[(gid, back)]["own"].append(lives(o, take))
    else: res[(gid, back)]["seq"][name].append(lives(o, take))

# stage 2: the sequences that lived, DICE more dice each (trials 2..)
rows, keys = [], []
for (gid, back), v in res.items():
    take = games[gid]["frames"] - back
    alive = [n for n, l in v["seq"].items() if all(l)][:6]
    for name in alive:
        sq = dict(seqs)[name]
        for t in range(2, a.dice + 2): rows.append((gid, take, t, games[gid]["inp"] + " " + sq)); keys.append((gid, back, name, t))
print(f"stage 2: {len(rows)} tries", flush=True)
out = run_rows(rows, 1, prefix="r1_", full=True, workers=a.workers) if rows else []
for (gid, back, name, t), o in zip(keys, out):
    res[(gid, back)]["seq"][name].append(lives(o, games[gid]["frames"] - back))

# the verdicts
final = {}
for (gid, back), v in res.items():
    own = sum(v["own"]) / max(1, len(v["own"]))
    robust = {n: sum(l) / len(l) for n, l in v["seq"].items() if len(l) > 1}
    best = max(robust.items(), key=lambda kv: kv[1]) if robust else (None, 0)
    final[f"{gid}:{back}"] = {"own": own, "best": best[0], "best_p": best[1], "escapable": best[1] >= 0.75 and own <= 0.5, "rivets_left": games[gid].get("rivets_left"), "frames": games[gid]["frames"],
                              "take": v["take"], "moves": {n: sum(l) / len(l) for n, l in v["seq"].items()}}
json.dump(final, open(f"{H}/runs/{a.batch}/escape.json", "w"), indent=0)

print(f"\n{len(deaths)} fireball deaths from {a.batch}: how far before the death was it still escapable?")
print("(own: how often his own play lives 6 s with new dice; escapable: a short sequence lives in 3 of 4+ new dice while his own play mostly doesn't)")
for back in backs:
    vs = [v for k, v in final.items() if int(k.split(":")[1]) == back]
    if not vs: continue
    print(f"  {back / 60:4.1f} s before: his own play lives {100 * sum(v['own'] for v in vs) / len(vs):4.0f}%   escapable {sum(v['escapable'] for v in vs):3d} of {len(vs)}   "
          f"best moves: {', '.join(f'{n} ({c})' for n, c in collections.Counter(v['best'] for v in vs if v['escapable']).most_common(4))}")
for lab, test in (("1-2 rivets left", lambda r: r in (1, 2)), ("3+ rivets left", lambda r: r is not None and r >= 3)):
    print(f"  {lab}:")
    for back in backs:
        vs = [v for k, v in final.items() if int(k.split(":")[1]) == back and test(v["rivets_left"])]
        if vs: print(f"    {back / 60:4.1f} s before: own {100 * sum(v['own'] for v in vs) / len(vs):4.0f}%   escapable {sum(v['escapable'] for v in vs)} of {len(vs)}")
