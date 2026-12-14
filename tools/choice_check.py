#!/usr/bin/env python3
"""choice_check.py BATCH [--n 300] [--dice 4]: is the simulator right about the hammer-or-rivets choice? (Matt's #5, 2026-11-23.)
BATCH's records carry every such choice ("choices": frame:kind:p_hammer:p_rivets:chosen). N of them are replayed from the choice's
frame with each option forced ("R:0:1:ham" / "R:0:1:noham": take / skip the middle hammer from then on), DICE new dice each, the
game stopped 600 frames later. Output: for both options, how often he lived against what the simulator predicted (its touch share
over 240 frames), by bins of the predicted difference; and how often the simulator's pick was the worse option."""
import argparse, collections, json, os, random, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats
from scenario_test import run_rows, H
ap = argparse.ArgumentParser(); ap.add_argument("batch"); ap.add_argument("--n", type=int, default=300); ap.add_argument("--dice", type=int, default=4); ap.add_argument("--seed", type=int, default=1); ap.add_argument("--to-end", action="store_true", help="play each replay to the board's end (clear or death) instead of stopping 600 frames after the choice")
a = ap.parse_args()
stats.use_starts(a.batch)
stats.ensure_ram(); grid = stats.grid_dir(); shutil.rmtree(grid, ignore_errors=True); os.makedirs(grid, exist_ok=True); os.environ["SHOW_GRID"] = grid
os.environ["DICE"] = "1"; os.environ.setdefault("ANALYSIS_LABEL", "Hammer-choice calibration")
if not a.to_end: os.environ["STOP_AFTER"] = "600"
else: os.environ.pop("STOP_AFTER", None)
games = {g["id"]: g for g in stats.load(a.batch, inputs=True)}
moments = []
for g in games.values():
    for c in (g.get("choices") or "").split():
        f, kind, pa, pb, chosen = c.split(":")
        if kind == "ham" and float(pa) >= 0 and float(pb) >= 0: moments.append((g["id"], int(f), float(pa), float(pb), chosen))
random.Random(a.seed).shuffle(moments); moments = moments[:a.n]
rows, keys = [], []
for gid, f, pa, pb, chosen in moments:
    for opt in ("ham", "noham"):
        for t in range(1, a.dice + 1):
            rows.append((gid, f, t, games[gid]["inp"] + f" R:0:1:{opt}")); keys.append((gid, f, opt))
print(f"{len(moments)} choice moments, {len(rows)} replays", flush=True)
out = run_rows(rows, 1, prefix="r1_", full=True)
res = collections.defaultdict(lambda: {"ham": [], "noham": [], "take": None})
for (gid, f, opt), o in zip(keys, out):
    if o is not None and o.get("take") and not res[(gid, f)]["take"]: res[(gid, f)]["take"] = o["take"]
    res[(gid, f)][opt].append(o is not None and (o["outcome"] == "clear" if a.to_end else (o["outcome"] in ("clear", "alive") or o["frames"] >= f + 600)))
rows_out = []
for gid, f, pa, pb, chosen in moments:
    r = res[(gid, f)]
    if not r["ham"] or not r["noham"]: continue
    rows_out.append({"gid": gid, "f": f, "pa": pa, "pb": pb, "chosen": chosen, "ham": sum(r["ham"]) / len(r["ham"]), "noham": sum(r["noham"]) / len(r["noham"]), "take": r["take"]})
json.dump(rows_out, open(f"{H}/runs/{a.batch}/choice_check{'_end' if a.to_end else ''}{'_d%d' % a.dice if a.dice != 4 else ''}.json", "w"), indent=0)
n = len(rows_out)
print(f"\n{n} moments. Real survival with new dice: take the hammer {100 * sum(r['ham'] for r in rows_out) / n:.0f}%, skip it {100 * sum(r['noham'] for r in rows_out) / n:.0f}%")
print(f"the simulator's pick (lower touch share by the margin) was the better option in reality in {100 * sum((r['ham'] >= r['noham']) == (r['chosen'] == 'hammer') for r in rows_out) / n:.0f}% of moments; the two options differed by 25+ points in {sum(abs(r['ham'] - r['noham']) >= 0.25 for r in rows_out)} moments")
print("\npredicted difference (p_rivets - p_hammer) -> real survival (hammer / rivets):")
for lo, hi in ((-1, -0.3), (-0.3, -0.1), (-0.1, 0.1), (0.1, 0.3), (0.3, 1.01)):
    vs = [r for r in rows_out if lo <= r["pb"] - r["pa"] < hi]
    if vs: print(f"  [{lo:+.1f}, {hi:+.1f}): {len(vs):3d} moments: hammer {100 * sum(r['ham'] for r in vs) / len(vs):3.0f}%  rivets {100 * sum(r['noham'] for r in vs) / len(vs):3.0f}%   (sim says hammer touch {100 * sum(r['pa'] for r in vs) / len(vs):.0f}%, rivets {100 * sum(r['pb'] for r in vs) / len(vs):.0f}%)")
