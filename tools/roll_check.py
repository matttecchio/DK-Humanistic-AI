#!/usr/bin/env python3
"""roll_check.py [--margin 0.25] [--dice 10] [--safe 300] [--sets k=v ...]: the dice-blind rollout rule (riv_roll) replayed where it
matters: the value map's weak moments and safe controls (runs/weak_options.jsonl), his own play vs the rule on, DICE new dice, 6 s,
from the saved states. Needs the rollout-capable runner: DKH_BIN=native/build/dkh_roll. Reports survival own vs rule on each group,
how often the rule fired, and the net weighted to the real mix of moments (weak 0.9%, safe 99%). Output: runs/roll_check.txt."""
import argparse, collections, json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats
from scenario_test import run_rows, H
ap = argparse.ArgumentParser(); ap.add_argument("--margin", type=float, default=0.25); ap.add_argument("--dice", type=int, default=10); ap.add_argument("--safe", type=int, default=300); ap.add_argument("--sets", nargs="*", default=[]); ap.add_argument("--out", default="roll_check.txt")
a = ap.parse_args()
os.environ.setdefault("DKH_BIN", f"{H}/native/build/dkh_roll")
recs = [json.loads(l) for l in open(f"{H}/runs/weak_options.jsonl")]
weak = [r for r in recs if r["grp"] == "weak"]; safe = [r for r in recs if r["grp"] == "safe"][:a.safe]
games = {}
for b in ("hv2", "hv3"):
    stats.use_starts(b)
    for g in stats.load(b, inputs=True): games[(b, g["id"])] = g
stats.ensure_ram(); grid = stats.grid_dir(); shutil.rmtree(grid, ignore_errors=True); os.makedirs(grid, exist_ok=True); os.environ["SHOW_GRID"] = grid
os.environ["STOP_AFTER"] = "360"; os.environ["DICE"] = "1"; os.environ["ANALYSIS_LABEL"] = "Dice-blind rollout rule: his play vs the rule"; os.environ.pop("FAST_FORCE", None)
rows, keys = [], []
for r in weak + safe:
    sdir = "m2" if r["batch"] == "hv2" else "m3"; f0 = r["f"] - 24
    base = games[(r["batch"], r["id"])]["inp"] + f" X:{sdir}/{r['id']}_{f0}:{f0}"
    for t in range(1, a.dice + 1): rows.append((r["id"], r["f"], 800 + t, base)); keys.append((r["grp"], r["id"], r["f"]))
print(f"{len(weak)} weak + {len(safe)} safe moments; {len(rows)} replays x 2", flush=True)
own = run_rows(rows, 1, prefix="r1_", full=True)
rule = run_rows(rows, 1, sets=tuple([f"riv_roll={a.margin}"] + a.sets), prefix="r1_", full=True)
res = collections.defaultdict(lambda: collections.defaultdict(list))
for k, o, u in zip(keys, own, rule):
    res[k]["own"].append(o is not None and o["outcome"] in ("clear", "alive")); res[k]["rule"].append(u is not None and u["outcome"] in ("clear", "alive"))
    res[k]["fired"].append(u is not None and (u.get("roll") or 0) > 0); res[k]["asks"].append((u or {}).get("roll_asks") or 0)
    res[k]["ask_log"].append((u or {}).get("ask_log") or "")
lines = [f"riv_roll {a.margin} {' '.join(a.sets)}"]; g = {}
for grp in ("weak", "safe"):
    ks = [k for k in res if k[0] == grp]
    if not ks: continue
    N = len(ks) * a.dice
    o = sum(sum(res[k]["own"]) for k in ks) / N; u = sum(sum(res[k]["rule"]) for k in ks) / N; fr = sum(sum(res[k]["fired"]) for k in ks) / N; asks = sum(sum(res[k]["asks"]) for k in ks) / N
    g[grp] = (u - o, fr)
    lines.append(f"{grp} moments ({len(ks)}): his own play {100 * o:.1f}%, the rule {100 * u:.1f}% ({100 * (u - o):+.1f} points); the rule fired in {100 * fr:.0f}% of the replays, {asks:.1f} asks per replay")
if "weak" in g and "safe" in g:
    lines.append(f"weighted to the real mix (weak 0.9%, safe 99%): net {100 * (0.009 * g['weak'][0] + 0.99 * g['safe'][0]):+.3f} points of survival per moment over 6 s (the value map's hindsight ceiling was +0.54); the rule fires at {100 * (0.009 * g['weak'][1] + 0.99 * g['safe'][1]):.1f}% of moments")
with open(f"{H}/runs/{a.out}.asks.jsonl", "w") as fo:
    for k in res: fo.write(json.dumps({"grp": k[0], "id": k[1], "f": k[2], "own": res[k]["own"], "rule": res[k]["rule"], "fired": res[k]["fired"], "ask_log": res[k]["ask_log"]}) + "\n")
print("\n".join(lines)); open(f"{H}/runs/{a.out}", "w").write("\n".join(lines) + "\n")
