#!/usr/bin/env python3
"""ceiling.py (2026-12-05): what the rule-based fast player clears from the SAME harvested moments the learned player trains on
(native/starts/m5h, from the hv5 batch), dice re-rolled, played to the end of the board: the yardstick for each curriculum stage.
He takes over on the frame after the saved state, as the learner does (a state is saved 24 frames before its moment line).
The strategic oracle's 93.6% (1 rivet left) used only moments 60+ frames before the game ended; the trainer samples every moment,
including ones a few frames before an unavoidable death, so its clear rate must be judged against this number, not that one.
Usage: ceiling.py [--left 1 2] [--n 1000] [--dice 3] [--seed 1]. Output: runs/ceiling_m5h.txt (appended)."""
import argparse, collections, glob, os, random, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import stats
from scenario_test import run_rows, H
ap = argparse.ArgumentParser(); ap.add_argument("--left", type=int, nargs="+", default=[1, 2]); ap.add_argument("--n", type=int, default=1000)
ap.add_argument("--dice", type=int, default=3); ap.add_argument("--seed", type=int, default=1); ap.add_argument("--workers", type=int, default=8); ap.add_argument("--horizon", type=int, default=11000)
a = ap.parse_args()
stats.use_starts("hv5")
games = {g["id"]: g for g in stats.load("hv5", inputs=True)}
info = {l.split()[0]: int(l.split()[1]) for l in open(f"{H}/native/starts/m5h/info.txt")}
moments = [l.split() for fn in sorted(glob.glob(f"{H}/native/starts/m5h/moments_*.txt")) for l in open(fn) if len(l.split()) >= 3]
stats.ensure_ram(); grid = stats.grid_dir(); os.makedirs(grid, exist_ok=True); os.environ["SHOW_GRID"] = grid
os.environ["DICE"] = "1"; os.environ.pop("FAST_FORCE", None); os.environ["STOP_AFTER"] = str(a.horizon)
rng = random.Random(a.seed)
out_lines = []
for left in a.left:
    pool = [m for m in moments if info.get(m[2], 9) == left]
    pick = rng.sample(pool, min(a.n, len(pool)))
    os.environ["ANALYSIS_LABEL"] = f"Yardstick: the fast player from the learner's {left}-rivet moments, dice re-rolled, to the end of the board"
    rows, keys = [], []
    for gid, f, st in pick:
        gid, f0 = int(gid), int(f) - 24
        if f0 + 2 >= games[gid]["frames"]: continue
        for t in range(1, a.dice + 1):
            rows.append((gid, f0 + 1, 900 + t, games[gid]["inp"] + f" X:{st}:{f0}")); keys.append((gid, f0))
    print(f"{left} left: {len(pick)} moments of {len(pool)}, {len(rows)} replays", flush=True)
    res = run_rows(rows, 5, workers=a.workers, prefix="r5_", full=True)
    per = collections.defaultdict(list); outs = collections.Counter()
    for k, o in zip(keys, res):
        oc = o["outcome"] if o else "none"; outs[oc] += 1; per[k].append(oc in ("clear", "alive"))
    rate = 100 * sum(sum(v) for v in per.values()) / max(1, sum(len(v) for v in per.values()))
    hopeless = sum(1 for v in per.values() if not any(v)); sure = sum(1 for v in per.values() if all(v))
    line = (f"{left} rivet(s) left: fast player clears {rate:.1f}% of {len(rows)} replays from {len(per)} moments ({a.dice} dice each); "
            f"moments never cleared {100 * hopeless / len(per):.1f}%, always cleared {100 * sure / len(per):.1f}%; outcomes {dict(outs)}")
    print(line, flush=True); out_lines.append(line)
with open(f"{H}/runs/ceiling_m5h.txt", "a") as fo:
    for l in out_lines: fo.write(l + "\n")
