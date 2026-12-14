#!/usr/bin/env python3
"""reflex_table.py ESCAPE.json [--back 30]: the last-second reflex (Matt, 2026-11-22: "focus in on those 10% fireball deaths. Can
they be avoided somehow? Jumped over?"). From an escape measurement's per-death verdicts with the board at the takeover ("take":
Mario x,y,ladder,jump; each fireball fx,fy; the rivet board adds headings), group the deaths by situation: the nearest fireball on
his girder (which side, how close), a ladder within reach, on a ladder; and for each situation, how often each single move lived
(new dice) against his own play. A move that wins clearly in a situation is a reflex he can be given."""
import argparse, collections, json
ap = argparse.ArgumentParser(); ap.add_argument("path"); ap.add_argument("--back", type=int, default=30); ap.add_argument("--min", type=int, default=8)
a = ap.parse_args()
d = json.load(open(a.path))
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
for k, v in d.items():
    if not k.endswith(f":{a.back}") or not v.get("take"): continue
    groups[situation(v["take"])].append(v)
print(f"{sum(len(g) for g in groups.values())} deaths, {a.back / 60:.1f} s before; moves' survival with new dice (his own play in brackets)")
for sit, vs in sorted(groups.items(), key=lambda kv: -len(kv[1])):
    if len(vs) < a.min: continue
    own = sum(v["own"] for v in vs) / len(vs)
    moves = collections.defaultdict(list)
    for v in vs:
        for n, p in v.get("moves", {}).items():
            if "then" not in n: moves[n].append(p)
    ranked = sorted(((sum(p) / len(p), n) for n, p in moves.items()), reverse=True)
    print(f"\n{sit}: {len(vs)} deaths, his own play lived {100 * own:.0f}%")
    for p, n in ranked[:5]: print(f"    {n:16s} {100 * p:4.0f}%")
