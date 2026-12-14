#!/usr/bin/env python3
"""rivet_pro_vs_us.py [--ours runs/fx01_fire] [--pros inps/barra_rivets.trace inps/player3_rivets.trace]
Positional habits on the rivet board: the experts' recordings against our own games, side by side (Matt, 2026-11-21: "you've got
pro player video and input you can use to figure out what the pros do"). Per frame (every 4th): where Mario is, which fireballs
share his girder and how close, whether he's boxed in, on a ladder, standing still, holding a hammer. Reported by rivets left."""
import argparse, collections, glob, os, sys
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FY = [240, 200, 160, 120, 80]
ap = argparse.ArgumentParser(); ap.add_argument("--ours", default=f"{H}/runs/fx01_fire"); ap.add_argument("--pros", nargs="*", default=[f"{H}/inps/barra_rivets.trace", f"{H}/inps/player3_rivets.trace"])
ap.add_argument("--levels", default="", help="pro boards at these levels only, e.g. 1,2,3,4")
a = ap.parse_args()

def girder(y):
    for i, fy in enumerate(FY):
        if abs(y - fy) <= 3: return i + 1
    return 0

def ours():
    # id f x y ham rivets|tiles|slot x y|...
    boards = collections.defaultdict(list)
    for p in glob.glob(f"{a.ours}/fl_*.txt"):
        for l in open(p):
            parts = l.strip().split("|")
            gid, f, x, y, ham, left = map(int, parts[0].split())
            fires = [tuple(map(int, q.split()[1:3])) for q in parts[2:]]
            boards[gid].append((f, x, y, ham, left, fires))
    return list(boards.values())

def pros():
    boards, cur, level = [], None, None
    for path in a.pros:
        for l in open(path):
            if l.startswith("start "): level = int(l.split()[2]); continue
            if l.startswith("board "): cur = []; cur_level = level; boards.append((cur_level, cur)); continue
            if l.startswith("end ") or cur is None: continue
            parts = l.strip().split("|")
            head = parts[0].split()
            if len(head) < 9: continue
            n, x, y = int(head[1]), int(head[2]), int(head[3])
            ham = int(head[6])
            fires = [tuple(map(int, q.split()[1:3])) for q in parts[1:] if q.startswith("F")]
            left = next((int(q.split()[1]) for q in parts[1:] if q.startswith("R ")), 8)
            if n % 4 == 0: cur.append((n, x, y, ham, left, fires))
    if a.levels:
        want = {int(v) for v in a.levels.split(",")}
        boards = [b for lv, b in boards if lv in want]
    else:
        boards = [b for lv, b in boards]
    return boards

def measure(boards):
    m = collections.defaultdict(lambda: collections.Counter())
    for rows in boards:
        if not rows: continue
        t0 = rows[0][0]
        for i, (f, x, y, ham, left, fires) in enumerate(rows):
            if left == 0: break
            k = "1-2 left" if left <= 2 else ("3-4 left" if left <= 4 else "5+ left")
            c = m[k]; c["frames"] += 1
            g = girder(y)
            if g == 0: c["on ladder"] += 1; continue
            same = [fx for fx, fy in fires if abs(fy - FY[g - 1]) <= 6]
            near = [fx for fx in same if abs(fx - x) <= 40]
            c["fireball on his girder within 40 px"] += bool(near)
            c["fireball on his girder within 20 px"] += any(abs(fx - x) <= 20 for fx in same)
            c["boxed (fireballs both sides within 60 px)"] += any(fx < x and x - fx <= 60 for fx in same) and any(fx > x and fx - x <= 60 for fx in same)
            above = [fx for fx, fy in fires if g <= 4 and abs(fy - FY[g]) <= 6 and abs(fx - x) <= 24]
            c["fireball on the girder above within 24 px"] += bool(above)
            c["holding a hammer"] += bool(ham)
            c["fireballs out (sum)"] += len(fires)
            if i >= 2 and rows[i - 2][1] == x and girder(rows[i - 2][2]) == g: c["standing still (8 frames)"] += 1
            if same: c["nearest on his girder (sum px)"] += min(abs(fx - x) for fx in same); c["nearest n"] += 1
        m["all"]["boards"] += 1
        done = next((f for f, _, _, _, left, _ in rows if left == 0), None)
        if done: m["all"]["cleared"] += 1; m["all"]["clear frames (sum)"] += done - t0
    return m

def show(name, m):
    allc = m["all"]
    print(f"\n{name}: {allc['boards']} boards, {allc['cleared']} cleared, mean time to clear {allc['clear frames (sum)'] / max(1, allc['cleared']):.0f} frames")
    for k in ("5+ left", "3-4 left", "1-2 left"):
        c = m[k]; n = max(1, c["frames"]); on = max(1, n - c["on ladder"])
        print(f"  {k}: {n * 4 / 60:5.0f} s per board" if False else f"  {k} ({n * 4 / 60 / max(1, allc['boards']):.0f} s per board):")
        print(f"    on a ladder {100 * c['on ladder'] / n:4.1f}%   standing still {100 * c['standing still (8 frames)'] / on:4.1f}%   holding a hammer {100 * c['holding a hammer'] / on:4.1f}%   fireballs out {c['fireballs out (sum)'] / on:.2f}")
        print(f"    fireball on his girder within 40 px {100 * c['fireball on his girder within 40 px'] / on:4.1f}%   within 20 px {100 * c['fireball on his girder within 20 px'] / on:4.1f}%   boxed {100 * c['boxed (fireballs both sides within 60 px)'] / on:4.1f}%   one above within 24 px {100 * c['fireball on the girder above within 24 px'] / on:4.1f}%   nearest on his girder {c['nearest on his girder (sum px)'] / max(1, c['nearest n']):.0f} px")

show("ours (" + os.path.basename(a.ours) + ")", measure(ours()))
show("the experts" + (f" (levels {a.levels})" if a.levels else ""), measure(pros()))
