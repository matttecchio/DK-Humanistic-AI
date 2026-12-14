#!/usr/bin/env python3
"""danger_table.py BATCH LOGDIR [--n 300] [--dice 4]: the value of each move at ordinary danger moments (2026-11-23; the last-second
table built from deaths only misled). LOGDIR holds the DANGERLOG lines "game frame move hit" from BATCH's games: the frames where his
best move could meet a fireball within 48 frames, or he waited with his route blocked. N of them (survivors and deaths alike) are
replayed from that frame: his own play and each single move (left, right, up, down, jump left, jump right, still; 45 frames), DICE
new dice each, the game stopped 6 s later. Output: by situation (as reflex_table.py groups them), each move's survival against his own.
Results: runs/BATCH/danger_table.json (per moment, with the board), and the printed table."""
import argparse, collections, glob, json, os, random, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats
from scenario_test import run_rows, H
L, R, U, D, J = 1, 2, 4, 8, 16
MOVES = {"left": L, "right": R, "up": U, "down": D, "jump left": J | L, "jump right": J | R, "still": 0}
ap = argparse.ArgumentParser(); ap.add_argument("batch"); ap.add_argument("logdir"); ap.add_argument("--n", type=int, default=300); ap.add_argument("--dice", type=int, default=4); ap.add_argument("--seed", type=int, default=1)
a = ap.parse_args()
STOP = 360
stats.use_starts(a.batch)
stats.ensure_ram(); grid = stats.grid_dir(); shutil.rmtree(grid, ignore_errors=True); os.makedirs(grid, exist_ok=True); os.environ["SHOW_GRID"] = grid
os.environ["STOP_AFTER"] = str(STOP); os.environ["DICE"] = "1"; os.environ.setdefault("ANALYSIS_LABEL", "Danger-moment table")
games = {g["id"]: g for g in stats.load(a.batch, inputs=True)}
moments = []
for p in glob.glob(f"{a.logdir}/dl_*.txt"):
    for l in open(p):
        try: gid, f, move, hit = l.split(); gid, f = int(gid), int(f)
        except ValueError: continue
        if gid in games and f > 10 and f < games[gid]["frames"] - 10: moments.append((gid, f, move))
random.Random(a.seed).shuffle(moments); moments = moments[:a.n]
rows, keys = [], []
for gid, f, move in moments:
    for t in range(1, a.dice + 1):
        rows.append((gid, f, t, games[gid]["inp"])); keys.append((gid, f, "own"))
        for name, m in MOVES.items():
            rows.append((gid, f, t, games[gid]["inp"] + f" S:{m}:{46 if m & J else 45}:x")); keys.append((gid, f, name))
print(f"{len(moments)} danger moments from {len(set(g for g, _, _ in moments))} games, {len(rows)} replays", flush=True)
out = run_rows(rows, 1, prefix="r1_", full=True)
res = collections.defaultdict(lambda: {"take": None, "moves": collections.defaultdict(list)})
for (gid, f, name), o in zip(keys, out):
    if o is not None and o.get("take") and not res[(gid, f)]["take"]: res[(gid, f)]["take"] = o["take"]
    res[(gid, f)]["moves"][name].append(o is not None and (o["outcome"] in ("clear", "alive") or o["frames"] >= f + STOP))
final = []
for (gid, f, move) in moments:
    r = res[(gid, f)]
    final.append({"gid": gid, "f": f, "his_move": move, "take": r["take"], "died_in_game": games[gid]["outcome"] != "clear", "moves": {n: sum(l) / len(l) for n, l in r["moves"].items()}})
json.dump(final, open(f"{H}/runs/{a.batch}/danger_table.json", "w"), indent=0)

FY = [240, 200, 160, 120, 80]
LADS = {1: [24, 120, 224], 2: [32, 88, 160, 216], 3: [40, 120, 208], 4: [48, 80, 168, 200]}
def girder(y):
    for i, fy in enumerate(FY):
        if abs(y - fy) <= 3: return i + 1
    return 0
def situation(take):
    head, *rest = take.split("|")[0].split(";")
    mx, my, lad, jmp = map(int, head.split(",")[:4])
    fires = [tuple(map(int, q[1:].split(","))) for q in rest if q.startswith("f")]
    g = girder(my)
    if lad: return "on a ladder"
    if not g: return "in the air"
    same = [(fx - mx) for fx, fy in fires if abs(fy - FY[g - 1]) <= 6]
    near = min(same, key=abs) if same else None
    side = "none on his girder" if near is None else ("fireball left" if near < 0 else "fireball right") + (" close" if abs(near) <= 24 else " mid" if abs(near) <= 48 else " far")
    both = any(v < 0 for v in same) and any(v > 0 for v in same)
    ladder = any(abs(lx + 4 - mx) <= 12 for lx in LADS.get(g, [])) or any(abs(lx + 4 - mx) <= 12 for lx in LADS.get(g - 1, []))
    return side + (", boxed" if both else "") + (", ladder at hand" if ladder else "")
groups = collections.defaultdict(list)
for v in final:
    if v["take"]: groups[situation(v["take"])].append(v)
print(f"\n{len(final)} danger moments; each move's survival over 6 s with new dice, against his own play")
for sit, vs in sorted(groups.items(), key=lambda kv: -len(kv[1])):
    if len(vs) < 8: continue
    own = sum(v["moves"].get("own", 0) for v in vs) / len(vs)
    ranked = sorted(((sum(v["moves"].get(n, 0) for v in vs) / len(vs), n) for n in MOVES), reverse=True)
    print(f"\n{sit}: {len(vs)} moments, his own play lived {100 * own:.0f}%")
    for p, n in ranked[:4]: print(f"    {n:12s} {100 * p:4.0f}%")
