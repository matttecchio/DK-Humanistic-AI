#!/usr/bin/env python3
"""choice_features.py CHOICE_CHECK.json: what predicts whether the hammer or the rivets is the better choice? (Matt's #5.)
Each moment has the board at the choice ("take": Mario x,y,...; fireballs fx,fy; headings) and the real clear rate of each option
forced (ham / noham, new dice). For simple features of the board, the mean advantage of the hammer (ham - noham) by feature value,
and how a rule "take the hammer when FEATURE holds" would have done against his actual choices and the simulator's."""
import collections, json, sys
d = json.load(open(sys.argv[1]))
FY = [240, 200, 160, 120, 80]
def feats(take):
    head, *rest = take.split("|")[0].split(";")
    mx, my = map(int, head.split(",")[:2])
    fires = [tuple(map(int, q[1:].split(","))) for q in rest if q.startswith("f")]
    g = lambda fy: min(range(5), key=lambda i: abs(fy - FY[i])) + 1
    right = sum(1 for fx, fy in fires if fx >= 128); upper = sum(1 for fx, fy in fires if g(fy) >= 4)
    upper_right = sum(1 for fx, fy in fires if g(fy) >= 4 and fx >= 128); g4 = sum(1 for fx, fy in fires if g(fy) == 4)
    near = sum(1 for fx, fy in fires if abs(fx - mx) <= 60 and abs(g(fy) - g(my)) <= 1)
    return {"fireballs on the right": right, "fireballs on girders 4-5": upper, "fireballs on girders 4-5, right": upper_right, "fireballs on girder 4": g4, "fireballs within 60 px and a girder": near,
            "Mario's girder": g(my), "Mario right of 128": int(mx >= 128)}
rows = [r for r in d if r.get("take")]
n = len(rows)
act = sum(r["ham"] if r["chosen"] == "hammer" else r["noham"] for r in rows) / n
print(f"{n} moments; his choices clear {100 * act:.1f}%, always hammer {100 * sum(r['ham'] for r in rows) / n:.1f}%, always rivets {100 * sum(r['noham'] for r in rows) / n:.1f}%, perfect {100 * sum(max(r['ham'], r['noham']) for r in rows) / n:.1f}%\n")
for name in feats(rows[0]["take"]):
    by = collections.defaultdict(list)
    for r in rows: by[feats(r["take"])[name]].append(r)
    print(f"{name}:")
    for v in sorted(by):
        vs = by[v]
        print(f"   = {v}: {len(vs):3d} moments; hammer {100 * sum(r['ham'] for r in vs) / len(vs):3.0f}%  rivets {100 * sum(r['noham'] for r in vs) / len(vs):3.0f}%  (he took the hammer in {100 * sum(r['chosen'] == 'hammer' for r in vs) / len(vs):.0f}%)")
    # the best threshold rule: hammer when value >= t
    best = None
    vals = sorted(set(feats(r["take"])[name] for r in rows))
    for t in vals:
        rule = sum(r["ham"] if feats(r["take"])[name] >= t else r["noham"] for r in rows) / n
        if not best or rule > best[0]: best = (rule, t)
    print(f"   rule 'hammer when {name} >= {best[1]}': {100 * best[0]:.1f}%\n")
