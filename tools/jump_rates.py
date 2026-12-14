#!/usr/bin/env python3
"""jump_rates.py BATCH: how often each kind of jump kills him. Needs the "jumps" field (per-game counts by kind, from 2026-11-21):
jumps of each kind per game, deaths while in the air after that kind, and the death rate per jump."""
import collections, json, glob, os, sys
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
g = [json.loads(l) for p in glob.glob(f"{H}/runs/{sys.argv[1]}/games_*.jsonl") for l in open(p)]
jumps, deaths = collections.Counter(), collections.Counter()
for x in g:
    for k, v in (x.get("jumps") or {}).items(): jumps[k] += v
    w = x.get("riv_why") or ""
    if x["outcome"] != "clear" and "in the air" in w:
        kind = w.split("after ", 1)[1] if "after " in w else w
        kind = kind.replace("jumping a fireball", "jump the fireball").split(" to ")[0].split(" (")[0].strip()
        deaths[kind] += 1
print(f"{len(g)} games, {sum(x['outcome'] != 'clear' for x in g)} deaths, {sum(deaths.values())} of them in the air")
print(f"{'kind of jump':34s} {'per game':>9s} {'deaths':>7s} {'death rate per jump':>20s}")
for k in sorted(set(jumps) | set(deaths), key=lambda k: -jumps[k]):
    n = jumps[k]
    print(f"{k:34s} {n / len(g):9.2f} {deaths[k]:7d} {('%.1f%%' % (100 * deaths[k] / n)) if n else '-':>20s}")
