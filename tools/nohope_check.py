#!/usr/bin/env python3
"""nohope_check.py [--T 0.4] [--dice 10]: the riv_nohope rule (no clean option in his imagined futures -> jump the nearest fireball)
replayed on the moments where it would fire: his own play vs the rule on, DICE new dice, 6 s. The moments come from the option dumps
(runs/weak_options.jsonl: weak moments of the value map + safe controls), the trigger recomputed here from the dump and the board
(lowest contact share >= T, on a girder, a fireball at his height within 48 px). Output: runs/nohope_check.txt."""
import argparse, collections, json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats
from scenario_test import run_rows, H
ap = argparse.ArgumentParser(); ap.add_argument("--T", type=float, default=0.4); ap.add_argument("--dice", type=int, default=10); ap.add_argument("--dist", type=int, default=48)
a = ap.parse_args()
FY = [240, 200, 160, 120, 80]
recs = [json.loads(l) for l in open(f"{H}/runs/weak_options.jsonl")]
lab = {}
for b in ("hv2", "hv3"):
    for l in open(f"{H}/runs/{b}/labels2.jsonl"):
        r = json.loads(l); lab[(r["id"], r["f"])] = r
def minmc(r):
    m = [o["mc"] for o in r["opts"] if o["mc"] is not None]; return min(m) if m else None
def trig(r):
    if (minmc(r) or 0) < a.T: return False
    t = lab[(r["id"], r["f"])]["take"]; head, *rest = t.split("|")[0].split(";"); h = head.split(","); mx, my, ladf = int(h[0]), int(h[1]), int(h[2])
    gl = [i for i, fy in enumerate(FY) if abs(my - fy) <= 3]
    if ladf != 0 or not gl: return False
    near = [abs(int(q[1:].split(",")[0]) - mx) for q in rest if q.startswith("f") and abs(int(q[1:].split(",")[1]) - FY[gl[0]]) < 12]
    return any(4 <= d < a.dist for d in near)
fires = [r for r in recs if trig(r)]
stats.ensure_ram(); grid = stats.grid_dir(); shutil.rmtree(grid, ignore_errors=True); os.makedirs(grid, exist_ok=True); os.environ["SHOW_GRID"] = grid
os.environ["STOP_AFTER"] = "360"; os.environ["DICE"] = "1"; os.environ["ANALYSIS_LABEL"] = "No-clean-option jump: his play vs the rule"; os.environ.pop("FAST_FORCE", None)
games = {}
for b in ("hv2", "hv3"):
    stats.use_starts(b)
    for g in stats.load(b, inputs=True): games[(b, g["id"])] = g
rows, keys = [], []
for r in fires:
    sdir = "m2" if r["batch"] == "hv2" else "m3"; f0 = r["f"] - 24
    base = games[(r["batch"], r["id"])]["inp"] + f" X:{sdir}/{r['id']}_{f0}:{f0}"
    for t in range(1, a.dice + 1):
        rows.append((r["id"], r["f"], 400 + t, base)); keys.append((r["grp"], r["id"], r["f"]))
print(f"{len(fires)} trigger moments ({sum(r['grp'] == 'weak' for r in fires)} weak, {sum(r['grp'] == 'safe' for r in fires)} safe); {len(rows)} replays x 2", flush=True)
own = run_rows(rows, 1, prefix="r1_", full=True)
rule = run_rows(rows, 1, sets=(f"riv_nohope={a.T}", f"riv_nohope_dist={a.dist}"), prefix="r1_", full=True)
res = collections.defaultdict(lambda: collections.defaultdict(list))
for k, o, u in zip(keys, own, rule):
    res[k]["own"].append(o is not None and o["outcome"] in ("clear", "alive")); res[k]["rule"].append(u is not None and u["outcome"] in ("clear", "alive"))
    res[k]["fired"].append(u is not None and (u.get("jumps") or {}).get("no hope", 0) > 0)
lines = []
for grp in ("weak", "safe"):
    ks = [k for k in res if k[0] == grp]
    if not ks: continue
    o = sum(sum(res[k]["own"]) for k in ks) / (len(ks) * a.dice); u = sum(sum(res[k]["rule"]) for k in ks) / (len(ks) * a.dice); fr = sum(sum(res[k]["fired"]) for k in ks) / (len(ks) * a.dice)
    lines.append(f"{grp} trigger moments ({len(ks)}): his own play {100 * o:.0f}%, the rule {100 * u:.0f}% ({100 * (u - o):+.0f} points); the rule's jump fired in {100 * fr:.0f}% of the replays")
tp = sum(1 for k in res if k[0] == "weak") / 265 * 0.9; fp = sum(1 for k in res if k[0] == "safe") / 3830 * 99
if res:
    gw = sum(sum(res[k]["rule"]) - sum(res[k]["own"]) for k in res if k[0] == "weak") / max(1, a.dice * sum(1 for k in res if k[0] == "weak"))
    gs = sum(sum(res[k]["rule"]) - sum(res[k]["own"]) for k in res if k[0] == "safe") / max(1, a.dice * sum(1 for k in res if k[0] == "safe"))
    lines.append(f"weighted to the real mix of moments (weak 0.9%, safe 99%): fires per 100 moments true {tp:.2f}, false {fp:.2f}; net {100 * (tp * gw + fp * gs):+.3f} points of survival per 100 moments (positive = adopt-worthy, then the 10k test)")
print("\n".join(lines)); open(f"{H}/runs/nohope_check.txt", "w").write("\n".join(lines) + "\n")
