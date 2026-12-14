#!/usr/bin/env python3
"""rivet_smashes.py [--ours runs/fx01_fire] [--pros inps/barra_rivets.trace inps/player3_rivets.trace] [--levels 1,2,3,4]
Matt (2026-11-21): "I tend to have less fireballs on the right hand side. Compare the number of fireballs that end up NOT being
trapped on the left side once the left rivets are all removed, pros vs yours. I think there may be a fundamental lack of smashing."
Fireballs on this board only disappear when smashed, so a drop in their count is a smash, and the next new one's side is where it
respawned. After the left sweep (4 or fewer rivets left): fireballs on the right (x >= 128), trapped on the left (x < 72 on
girders 2-5, cut off by the left gaps), smashes per board and where the respawns appeared."""
import argparse, collections, glob, os
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FY = [240, 200, 160, 120, 80]
ap = argparse.ArgumentParser(); ap.add_argument("--ours", default=f"{H}/runs/fx01_fire"); ap.add_argument("--pros", nargs="*", default=[f"{H}/inps/barra_rivets.trace", f"{H}/inps/player3_rivets.trace"])
ap.add_argument("--levels", default="")
a = ap.parse_args()

def girder(y):
    for i, fy in enumerate(FY):
        if abs(y - fy) <= 6: return i + 1
    return 0

def ours():
    boards = collections.defaultdict(list)
    for p in glob.glob(f"{a.ours}/fl_*.txt"):
        for l in open(p):
            try:
                parts = l.strip().split("|")
                gid, f, x, y, ham, left = map(int, parts[0].split())
                fires = {int(q.split()[0]): tuple(map(int, q.split()[1:3])) for q in parts[2:] if len(q.split()) == 3}
            except (ValueError, IndexError):
                continue   # (a line cut short when a batch was stopped)
            boards[gid].append((f, x, y, left, fires))
    return list(boards.values())

def pros():
    boards, cur, level = [], None, None
    for path in a.pros:
        for l in open(path):
            if l.startswith("start "): level = int(l.split()[2]); continue
            if l.startswith("board "): cur = []; boards.append((level, cur)); continue
            if l.startswith("end ") or cur is None: continue
            parts = l.strip().split("|"); head = parts[0].split()
            if len(head) < 9: continue
            n, x, y = int(head[1]), int(head[2]), int(head[3])
            fires = {int(q.split()[0][1:]): tuple(map(int, q.split()[1:3])) for q in parts[1:] if q.startswith("F")}
            left = next((int(q.split()[1]) for q in parts[1:] if q.startswith("R ")), 8)
            if n % 4 == 0: cur.append((n, x, y, left, fires))
    want = {int(v) for v in a.levels.split(",")} if a.levels else None
    return [b for lv, b in boards if want is None or lv in want]

def measure(boards):
    c = collections.Counter(); n_boards = 0
    for rows in boards:
        if not rows: continue
        n_boards += 1
        prev = None
        for f, x, y, left, fires in rows:
            if left == 0: break
            phase = left <= 4
            if prev is not None:
                gone = set(prev) - set(fires)
                for k in gone: c["smashes"] += 1; c["smashes after the sweep"] += phase
                new = set(fires) - set(prev)
                for k in new:
                    if f - rows[0][0] > 60:   # (not the board's first fireballs)
                        c["respawns"] += 1; c["respawns on the left"] += fires[k][0] < 128
                        if phase: c["respawns after the sweep"] += 1; c["respawns on the left after the sweep"] += fires[k][0] < 128
            prev = fires
            if phase:
                c["frames"] += 1
                for fx, fy in fires.values():
                    c["out"] += 1
                    if fx >= 128: c["right"] += 1
                    elif fx < 72 and girder(fy) >= 2: c["trapped left"] += 1
                    else: c["middle or bottom left"] += 1
                c["mario right"] += x >= 128
    return c, n_boards

def show(name, c, n):
    fr = max(1, c["frames"])
    print(f"\n{name}: {n} boards; after the left sweep ({fr * 4 / 60 / max(1, n):.0f} s per board, Mario on the right {100 * c['mario right'] / fr:.0f}% of it):")
    print(f"  fireballs out {c['out'] / fr:.2f}: on the right {c['right'] / fr:.2f}, trapped on the left {c['trapped left'] / fr:.2f}, elsewhere {c['middle or bottom left'] / fr:.2f}")
    print(f"  smashes per board {c['smashes'] / max(1, n):.2f} (after the sweep {c['smashes after the sweep'] / max(1, n):.2f})")
    print(f"  respawns appearing on the left: {c['respawns on the left']} of {c['respawns']} ({100 * c['respawns on the left'] / max(1, c['respawns']):.0f}%); after the sweep {c['respawns on the left after the sweep']} of {c['respawns after the sweep']}")

show("ours (" + os.path.basename(a.ours) + ")", *measure(ours()))
show("the experts" + (f" (levels {a.levels})" if a.levels else ""), *measure(pros()))
