#!/usr/bin/env python3
"""frozen_top.py LOGDIR [BATCH]: Matt (2026-11-22): "he could have finished by going up the right and taking out the rivet next to a
frozen fireball just left of the top right rivet, and instead he sat under the ladder." From a fireball log (every 4 frames): the
moments with 5R the last rivet, Mario on girder 4's right (x >= 160) or on the ladders up from it, and a fireball on the top girder
left of 5R (x 120-175) that hasn't moved for 2 s or more (frozen). How long he waits there, whether he went up while it was still
frozen, and what became of those games (BATCH's records, if given)."""
import collections, glob, json, os, sys
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
logdir = sys.argv[1]; batch = sys.argv[2] if len(sys.argv) > 2 else None
FY = [240, 200, 160, 120, 80]
def girder(y):
    for i, fy in enumerate(FY):
        if abs(y - fy) <= 3: return i + 1
    return 0
boards = collections.defaultdict(list)
for p in glob.glob(f"{logdir}/fl_*.txt"):
    for l in open(p):
        try:
            parts = l.strip().split("|"); gid, f, x, y, ham, left = map(int, parts[0].split()); tiles = parts[1]
            fires = {int(q.split()[0]): tuple(map(int, q.split()[1:3])) for q in parts[2:] if len(q.split()) == 3}
        except (ValueError, IndexError): continue
        boards[gid].append((f, x, y, ham, left, tiles, fires))
rec = {}
if batch:
    rec = {json.loads(l)["id"]: json.loads(l) for p in glob.glob(f"{H}/runs/{batch}/games_*.jsonl") for l in open(p)}
episodes = []
for gid, rows in boards.items():
    still = {}   # slot -> (x, y, since frame)
    ep = None
    for f, x, y, ham, left, tiles, fires in rows:
        for k, (fx, fy) in fires.items():
            s = still.get(k)
            if s and s[0] == fx and s[1] == fy: pass
            else: still[k] = (fx, fy, f)
        for k in list(still):
            if k not in fires: del still[k]
        last5r = tiles == "00000001"
        under = girder(y) == 4 and x >= 160 or (80 < y < 120 and (164 <= x <= 175 or 200 <= x <= 207))
        frozen = [(k, s) for k, s in still.items() if abs(s[1] - 80) <= 6 and 120 <= s[0] <= 175 and f - s[2] >= 120]
        if last5r and under and frozen:
            if ep is None: ep = {"gid": gid, "start": f, "fz_x": frozen[0][1][0], "fz_since": frozen[0][1][2], "went_up": False}
            ep["end"] = f
        elif ep is not None:
            # he left the zone: up (y < 118 on a ladder or girder 5) or elsewhere
            ep["went_up"] = y < 112
            ep["after_fz_still"] = any(abs(s[1] - 80) <= 6 and 120 <= s[0] <= 175 for s in still.values())
            episodes.append(ep); ep = None
    if ep is not None: ep["went_up"] = False; ep["unfinished"] = True; episodes.append(ep)
print(f"{len(boards)} games; {len(episodes)} episodes of waiting on girder 4's right (or its ladders) with 5R left and a fireball frozen on the top girder left of it")
if not episodes: sys.exit()
waits = sorted((e["end"] - e["start"]) / 60 for e in episodes)
print(f"waits: median {waits[len(waits) // 2]:.1f} s, over 3 s in {sum(w > 3 for w in waits)}, over 6 s in {sum(w > 6 for w in waits)}")
print(f"left the zone going up: {sum(e['went_up'] for e in episodes)}; still waiting when the game ended: {sum(e.get('unfinished', False) for e in episodes)}")
if rec:
    out = collections.Counter()
    for e in episodes:
        r = rec.get(e["gid"])
        if r: out[r["outcome"] if r["outcome"] == "clear" else ("timer" if r["cause"] != "fireball" and r["frames"] > 6000 else "fireball")] += 1
    print("outcome of those games:", dict(out))
    long = [e for e in episodes if (e["end"] - e["start"]) / 60 > 3]
    out2 = collections.Counter()
    for e in long:
        r = rec.get(e["gid"])
        if r: out2[r["outcome"] if r["outcome"] == "clear" else ("timer" if r["cause"] != "fireball" and r["frames"] > 6000 else "fireball")] += 1
    print("of the waits over 3 s:", dict(out2))
