#!/usr/bin/env python3
"""scenario_drill.py BATCH REVIEW.txt MOVES.json [--back 90] [--dice 3]: Matt (2026-11-25): "we need to more effectively determine
those situations and not group them with other situations that look similar but are not." For each reviewed death (REVIEW.txt:
"id #n ...: class"), the board 1.5 s before is described by its fireballs relative to Mario (girder above/below/same, left/right,
near/mid/far, coming towards him or not). Every death of the same coarse class is described the same way, and split into: an exact
match of the reviewed death's configuration, a close match (the same fireballs by girder and side, distances ignored), and the rest.
Matt's move for that scenario (MOVES.json: {"#n": "S:..."} press sequences) is then replayed on each group against his own play, new
dice. If the move wins on the matches and not on the rest, the match is the trigger for a rule."""
import argparse, collections, json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats
from scenario_test import run_rows, H
ap = argparse.ArgumentParser(); ap.add_argument("batch"); ap.add_argument("review"); ap.add_argument("moves"); ap.add_argument("--back", type=int, default=90); ap.add_argument("--dice", type=int, default=3); ap.add_argument("--per", type=int, default=120)
a = ap.parse_args()
stats.use_starts(a.batch)
stats.ensure_ram(); grid = stats.grid_dir(); shutil.rmtree(grid, ignore_errors=True); os.makedirs(grid, exist_ok=True); os.environ["SHOW_GRID"] = grid
os.environ["DICE"] = "1"; os.environ.setdefault("ANALYSIS_LABEL", "Scenario drill")
games = {g["id"]: g for g in stats.load(a.batch, inputs=True)}
moves = json.load(open(a.moves))
ALL = ['2L', '4L', '5L', '3L', '3R', '2R', '4R', '5R']; FY = [240, 200, 160, 120, 80]
def band(y):
    for i, fy in enumerate(FY):
        if abs(y - fy) <= 3: return f'girder {i + 1}'
    for i, fy in enumerate(FY):
        if 3 < fy - y <= 16: return f'in the air over girder {i + 1}'
    return 'on a ladder'
def cls(x):
    pulled = {p.split('@')[0] for p in x['pulled'].split()}; rem = [r for r in ALL if r not in pulled]
    w = (x.get('riv_why') or '')
    move = ('escape jump over a gap' if 'escape over' in w else 'route gap jump' if 'jump the gap' in w else 'fireball jump' if ('jumping a fir' in w or 'jump the fireball' in w) else 'climbing' if ('climb' in w or 'back down' in w or 'back up' in w) else 'timer' if (x['cause'] != 'fireball' and x['frames'] > 6000) else 'walking/waiting')
    zone = 'left' if x['x'] < 72 else 'middle' if x['x'] < 184 else 'right'
    return (f"{len(rem)} left ({'+'.join(rem[:3])})", band(x['y']), zone, move)
def girder_of(y): return min(range(5), key=lambda i: abs(y - FY[i])) + 1
def signature(take):
    head, *rest = take.split("|")[0].split(";")
    mx, my = map(int, head.split(",")[:2]); mg = girder_of(my)
    heads = {}
    if "|rv|" in take:
        for q in take.split("|rv|")[1].split("|")[0].split(";"):
            try: fx, fy, vx, vy = q.split(","); heads[(int(fx), int(fy))] = float(vx)
            except ValueError: pass
    fires = [tuple(map(int, q[1:].split(","))) for q in rest if q.startswith("f")]
    full, coarse = [], []
    for fx, fy in fires:
        dg = max(-2, min(2, girder_of(fy) - mg)); side = "L" if fx < mx else "R"; d = abs(fx - mx)
        if d > 128 and dg != 0: continue   # far and on another girder: ignored
        dist = "near" if d <= 32 else "mid" if d <= 72 else "far"
        vx = heads.get((fx, fy), 0); toward = "toward" if (fx - mx) * vx < -0.05 else "away" if (fx - mx) * vx > 0.05 else "still"
        full.append((dg, side, dist, toward)); coarse.append((dg, side))
    return (mg, mx // 32, tuple(sorted(full))), (mg, tuple(sorted(coarse)))
reviewed = {}
for l in open(a.review):
    if not l.strip(): continue
    gid, rest = l.split(None, 1); tag = rest.split()[0]
    reviewed[tag] = int(gid)
deaths = [g for g in games.values() if g["outcome"] != "clear"]
# phase 1: the board 1.5 s before every death of the reviewed classes (one replay each, stopped at once)
os.environ["STOP_AFTER"] = "1"
rows, keys = [], []
for tag, gid in reviewed.items():
    if tag not in moves: continue
    key = cls(games[gid])
    members = [g for g in deaths if cls(g) == key][:a.per]
    for g in members:
        rows.append((g["id"], g["frames"] - a.back, 0, g["inp"])); keys.append((tag, g["id"]))
print(f"phase 1: {len(rows)} boards to read", flush=True)
out = run_rows(rows, 1, prefix="r1_", full=True)
sig = {}
for (tag, gid), o in zip(keys, out):
    if o and o.get("take"): sig[(tag, gid)] = signature(o["take"])
# phase 2: Matt's move vs his own play on the exact matches, the close matches and the rest
os.environ["STOP_AFTER"] = "360"
rows, keys = [], []
groups = {}
for tag, gid in reviewed.items():
    if tag not in moves or (tag, gid) not in sig: continue
    ref_full, ref_coarse = sig[(tag, gid)]
    # similarity: how many fireballs differ by (girder, side); 0-1 = close, 2 = near, more = the rest
    def dist(c1, c2):
        a1, a2 = collections.Counter(c1[1]), collections.Counter(c2[1])
        return sum((a1 - a2).values()) + sum((a2 - a1).values()) + (0 if c1[0] == c2[0] else 4)
    grp = {"exact": [], "close": [], "near": [], "rest": []}
    for (t, g), (sf, sc) in sig.items():
        if t != tag: continue
        d = dist(sc, ref_coarse)
        grp["exact" if sf == ref_full else "close" if d <= 1 else "near" if d <= 2 else "rest"].append(g)
    groups[tag] = (grp, ref_full)
    for gname, ids in grp.items():
        for g in ids:
            take = games[g]["frames"] - a.back
            for t in range(1, a.dice + 1):
                rows.append((g, take, t, games[g]["inp"])); keys.append((tag, gname, "his own play"))
                rows.append((g, take, t, games[g]["inp"] + " " + moves[tag])); keys.append((tag, gname, "Matt's move"))
print(f"phase 2: {len(rows)} replays", flush=True)
out = run_rows(rows, 1, prefix="r1_", full=True)
res = collections.defaultdict(lambda: collections.Counter())
for (tag, gname, mv), o in zip(keys, out):
    res[(tag, gname, mv)]["n"] += 1; res[(tag, gname, mv)]["lived"] += (o is not None and o["outcome"] in ("clear", "alive"))
for tag, (grp, ref_full) in groups.items():
    mg, zone, fl = ref_full
    desc = ", ".join(f"{'same girder' if dg == 0 else ('%d above' % dg if dg > 0 else '%d below' % -dg)} {side} {dist} {tw}" for dg, side, dist, tw in fl) or "no fireball near"
    print(f"\n{tag} (reviewed game {reviewed[tag]}): Mario on girder {mg}, x {zone * 32}-{zone * 32 + 31}; fireballs: {desc}")
    print(f"   move: {moves[tag]}")
    for gname in ("exact", "close", "near", "rest"):
        n = len(grp[gname])
        if not n: print(f"   {gname:5s}: 0 deaths"); continue
        own = res[(tag, gname, 'his own play')]; mm = res[(tag, gname, "Matt's move")]
        print(f"   {gname:5s}: {n:3d} deaths  his own play {100 * own['lived'] / max(1, own['n']):4.0f}%   Matt's move {100 * mm['lived'] / max(1, mm['n']):4.0f}%")
