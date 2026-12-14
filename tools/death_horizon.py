#!/usr/bin/env python3
"""death_horizon.py [--dice 10]: how far before a death is it decided? (Matt, 2026-11-26: "how would it look if he knew the dice?")
For every death in the harvested batches (hv2, hv3; states saved every 2 s in the right half), the game is replayed from the saved
state nearest 2, 6, 12 and 20 s before the death with his own play and DICE new dice, run to the end (clear or death). Survival by
how far back the dice were re-rolled: a death that survives a re-roll from 2 s back was the roll; one that recurs from 20 s back was
the position he was in. Output: runs/death_horizon.txt."""
import argparse, collections, glob, json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats
from scenario_test import run_rows, H
ap = argparse.ArgumentParser(); ap.add_argument("--dice", type=int, default=10)
a = ap.parse_args()
stats.ensure_ram(); grid = stats.grid_dir(); shutil.rmtree(grid, ignore_errors=True); os.makedirs(grid, exist_ok=True); os.environ["SHOW_GRID"] = grid
os.environ["DICE"] = "1"; os.environ["ANALYSIS_LABEL"] = "How far before a death is it decided?"; os.environ.pop("FAST_FORCE", None); os.environ.pop("STOP_AFTER", None)
BACK = {"2 s": 120, "6 s": 360, "12 s": 720, "20 s": 1200}
rows, keys = [], []; ndeaths = 0
for batch, sdir in (("hv2", "m2"), ("hv3", "m3")):
    stats.use_starts(batch)
    games = {g["id"]: g for g in stats.load(batch, inputs=True)}
    saved = collections.defaultdict(list)
    for p in glob.glob(f"{H}/native/starts/{sdir}/moments_*.txt"):
        for l in open(p):
            try: gid, f, name = l.split(); saved[int(gid)].append((int(f) - 24, name))
            except ValueError: continue
    for gid, g in games.items():
        if g["outcome"] == "clear" or gid not in saved: continue
        ndeaths += 1
        for lab, back in BACK.items():
            want = g["frames"] - back
            cands = [(f, nm) for f, nm in saved[gid] if f <= want]
            if not cands or want - max(cands)[0] > 120: continue
            f0, nm = max(cands)
            for t in range(1, a.dice + 1):
                rows.append((gid, f0 + 1, 300 + t, g["inp"] + f" X:{nm}:{f0}")); keys.append((lab, gid))
print(f"{ndeaths} deaths; {len(rows)} replays", flush=True)
out = run_rows(rows, 1, prefix="r1_", full=True)
res = collections.defaultdict(list)
for (lab, gid), o in zip(keys, out): res[(lab, gid)].append(o is not None and o["outcome"] == "clear")
lines = [f"{ndeaths} deaths from hv2/hv3; the same play with the dice re-rolled from N seconds before the death, {a.dice} dice each:"]
for lab in BACK:
    ks = [k for k in res if k[0] == lab]
    if not ks: continue
    surv = [sum(res[k]) / len(res[k]) for k in ks]
    lines.append(f"  from {lab:4s} back ({len(ks)} deaths): he clears {100 * sum(surv) / len(surv):.0f}% of the re-rolls; the death recurs in most rolls (<30% cleared) for {100 * sum(s < 0.3 for s in surv) / len(surv):.0f}% of deaths, almost never (>=90% cleared) for {100 * sum(s >= 0.9 for s in surv) / len(surv):.0f}%")
print("\n".join(lines)); open(f"{H}/runs/death_horizon.txt", "w").write("\n".join(lines) + "\n")
