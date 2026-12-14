#!/usr/bin/env python3
"""class_fix.py BATCH: Matt's prescribed moves tested on every death of a scenario class (2026-11-25: "identify the scenarios and
apply to those instances, not as a general rule"). The classes are the review-7 ones (rivets left, where he was, his last move);
for each, up to --per deaths from BATCH are replayed from 1.5 s and 2.5 s before, with his own play and Matt's move (plus a couple
of variants) forced, --dice new dice each, the game stopped 6 s after. Output: per class and move, how often he lived."""
import argparse, collections, json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats
from scenario_test import run_rows, H
L, R, U, D, J = 1, 2, 4, 8, 16
ap = argparse.ArgumentParser(); ap.add_argument("batch"); ap.add_argument("--per", type=int, default=50); ap.add_argument("--dice", type=int, default=3)
a = ap.parse_args()
stats.use_starts(a.batch)
stats.ensure_ram(); grid = stats.grid_dir(); shutil.rmtree(grid, ignore_errors=True); os.makedirs(grid, exist_ok=True); os.environ["SHOW_GRID"] = grid
os.environ["STOP_AFTER"] = "360"; os.environ["DICE"] = "1"; os.environ.setdefault("ANALYSIS_LABEL", "Review-7 class check")
games = {g["id"]: g for g in stats.load(a.batch, inputs=True)}
ALL = ['2L', '4L', '5L', '3L', '3R', '2R', '4R', '5R']
def band(y):
    for i, fy in enumerate([240, 200, 160, 120, 80]):
        if abs(y - fy) <= 3: return f'girder {i + 1}'
    for i, fy in enumerate([240, 200, 160, 120, 80]):
        if 3 < fy - y <= 16: return f'in the air over girder {i + 1}'
    return 'on a ladder'
def cls(x):
    pulled = {p.split('@')[0] for p in x['pulled'].split()}; rem = [r for r in ALL if r not in pulled]
    w = (x.get('riv_why') or '')
    move = ('escape jump over a gap' if 'escape over' in w else 'route gap jump' if 'jump the gap' in w else 'fireball jump' if ('jumping a fir' in w or 'jump the fireball' in w) else 'climbing' if ('climb' in w or 'back down' in w or 'back up' in w) else 'timer' if (x['cause'] != 'fireball' and x['frames'] > 6000) else 'walking/waiting')
    zone = 'left' if x['x'] < 72 else 'middle' if x['x'] < 184 else 'right'
    return (f"{len(rem)} left ({'+'.join(rem[:3])})", band(x['y']), zone, move)
# Matt's moves per class (review 7), as press sequences "input:frames"
S = lambda *steps: "S:" + ",".join(f"{m}:{n}" for m, n in steps) + ":x"
CLASSES = {
    "#2  1 left (5R), air over girder 4, middle, escape jump":   (("1 left (5R)", "in the air over girder 4", "middle", "escape jump over a gap"), {"left, then down the middle ladder": S((L, 60), (D, 110)), "left 45": S((L, 45)), "down 45": S((D, 45))}),
    "#5  2 left (4R+5R), air over girder 2, middle, escape jump": (("2 left (4R+5R)", "in the air over girder 2", "middle", "escape jump over a gap"), {"left, jump left over 2L's gap, up": S((L, 30), (J | L, 46), (U, 100)), "jump left 45": S((J | L, 46)), "left, then up": S((L, 30), (U, 100))}),
    "#6  3 left, girder 3, middle, fireball jump":                (("3 left (2R+4R+5R)", "girder 3", "middle", "fireball jump"), {"left, then up": S((L, 40), (U, 110)), "left 45": S((L, 45)), "up 45": S((U, 45))}),
    "#9  3 left, on a ladder, middle, climbing":                   (("3 left (2R+4R+5R)", "on a ladder", "middle", "climbing"), {"down, right, jump right (to 2R)": S((D, 60), (R, 40), (J | R, 46)), "left, then up": S((L, 40), (U, 110)), "down 45": S((D, 45))}),
    "#10 2 left (4R+5R), air over girder 2, middle, climbing":    (("2 left (4R+5R)", "in the air over girder 2", "middle", "climbing"), {"left, jump left (the safe girder)": S((L, 20), (J | L, 46)), "jump left 45": S((J | L, 46)), "left 45": S((L, 45))}),
}
deaths = [g for g in games.values() if g["outcome"] != "clear"]
rows, keys = [], []
for name, (key, moves) in CLASSES.items():
    members = [g for g in deaths if cls(g) == key][:a.per]
    for g in members:
        for back in (90, 150):
            take = g["frames"] - back
            if take < 10: continue
            for t in range(1, a.dice + 1):
                rows.append((g["id"], take, t, g["inp"])); keys.append((name, back, "his own play"))
                for mn, sq in moves.items():
                    rows.append((g["id"], take, t, g["inp"] + " " + sq)); keys.append((name, back, mn))
    print(f"{name}: {len(members)} deaths", flush=True)
print(f"{len(rows)} replays", flush=True)
out = run_rows(rows, 1, prefix="r1_", full=True)
res = collections.defaultdict(lambda: collections.Counter())
for (name, back, mn), o in zip(keys, out):
    lived = o is not None and (o["outcome"] in ("clear", "alive") or o["frames"] >= o.get("take_frame", 0) + 360)
    # (the record's frames vs the takeover: lived 6 s if alive at the stop or cleared)
    res[(name, back, mn)]["n"] += 1; res[(name, back, mn)]["lived"] += (o is not None and o["outcome"] in ("clear", "alive"))
print("\nsurvival over 6 s with new dice, by class, how long before the death, and move:")
for name in CLASSES:
    print(f"\n{name}")
    for back in (90, 150):
        ks = [k for k in res if k[0] == name and k[1] == back]
        if not ks: continue
        print(f"  {back / 60:.1f} s before:")
        for k in sorted(ks, key=lambda k: -res[k]["lived"] / max(1, res[k]["n"])):
            print(f"     {k[2]:40s} {100 * res[k]['lived'] / max(1, res[k]['n']):4.0f}%  (n={res[k]['n']})")
