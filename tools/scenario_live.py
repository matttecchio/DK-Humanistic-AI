#!/usr/bin/env python3
"""scenario_live.py NAME "girder:xlo:xhi:target[:blocked]" "W:girder:x" [--games 2000] [--n 300] [--dice 3]
The survivor-inclusive drill (2026-11-26): the review drills valued Matt's destinations on deaths only and three rules built from them
lost or tied where they fired. This one plays GAMES ordinary games logging every moment that matches the scenario (SCENLOG: on that
girder, in that x range, heading for that target, and blocked if asked), survivors and deaths alike; then N of those moments are
replayed with his own play and with the destination forced (W:girder:x), DICE new dice each, stopped 6 s later. The destination's
value on the moments the rule would actually fire at. Output: runs/NAME_live/result.txt"""
import argparse, collections, glob, json, os, random, shutil, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats
from scenario_test import run_rows, H
ap = argparse.ArgumentParser(); ap.add_argument("name"); ap.add_argument("spec"); ap.add_argument("move"); ap.add_argument("--games", type=int, default=2000); ap.add_argument("--n", type=int, default=300); ap.add_argument("--dice", type=int, default=3); ap.add_argument("--level", type=int, default=1); ap.add_argument("--horizon", type=int, default=360, help="frames replayed after the moment (360 = 6 s; 9000 = to the end of the board)"); ap.add_argument("--batch", help="reuse this earlier live-drill batch (same scenario spec) instead of playing new games"); ap.add_argument("--first", type=int, default=60000)
a = ap.parse_args()
src = a.batch or a.name
d = f"{H}/runs/{src}_live"; os.makedirs(d, exist_ok=True)
if not os.path.exists(f"{H}/runs/{src}/meta.json"):
    env = dict(os.environ, SCENLOG=a.spec, SCENLOGDIR=d)
    subprocess.run([sys.executable, f"{H}/tools/run_batch.py", a.name, "--level", str(a.level), "--board", "4", "--games", str(a.games), "--first", str(a.first), "--native", "--ref", "none",
                    "--note", f"rivets at level {a.level}: {a.games:,} games logging the moments of scenario {a.spec} (survivors included) for the live drill"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
stats.use_starts(src)
stats.ensure_ram(); grid = stats.grid_dir(); shutil.rmtree(grid, ignore_errors=True); os.makedirs(grid, exist_ok=True); os.environ["SHOW_GRID"] = grid
os.environ["STOP_AFTER"] = str(a.horizon); os.environ["DICE"] = "1"; os.environ.setdefault("ANALYSIS_LABEL", f"Live drill {a.name}")
games = {g["id"]: g for g in stats.load(src, inputs=True)}
moments = []
for p in glob.glob(f"{d}/sl_*.txt"):
    for l in open(p):
        try: gid, f, mv, hit = l.split(); gid, f = int(gid), int(f)
        except ValueError: continue
        if gid in games and 10 < f < games[gid]["frames"] - 10: moments.append((gid, f))
random.Random(1).shuffle(moments); moments = moments[:a.n]
rows, keys = [], []
for gid, f in moments:
    for t in range(1, a.dice + 1):
        rows.append((gid, f, t, games[gid]["inp"])); keys.append((gid, f, "own"))
        rows.append((gid, f, t, games[gid]["inp"] + " " + a.move)); keys.append((gid, f, "dest"))
print(f"{len(moments)} moments of {a.spec} from {len(set(g for g, _ in moments))} games (of {len(games)}); {len(rows)} replays", flush=True)
out = run_rows(rows, 1, prefix="r1_", full=True)
res = collections.Counter(); n = collections.Counter(); died_game = collections.Counter()
for (gid, f, k), o in zip(keys, out):
    n[k] += 1; res[k] += (o is not None and o["outcome"] in ("clear", "alive"))
    if games[gid]["outcome"] != "clear": died_game[k] += 1; res[k + "_d"] += (o is not None and o["outcome"] in ("clear", "alive"))
lines = [f"scenario {a.spec}, destination {a.move}: {len(moments)} moments ({sum(1 for g, _ in moments if games[g]['outcome'] != 'clear')} from games he later lost)",
         f"  survival over {a.horizon / 60:.0f} s with new dice: his own play {100 * res['own'] / max(1, n['own']):.0f}%   the destination {100 * res['dest'] / max(1, n['dest']):.0f}%",
         f"  on the moments from games he lost: his own play {100 * res['own_d'] / max(1, died_game['own']):.0f}%   the destination {100 * res['dest_d'] / max(1, died_game['dest']):.0f}%"]
print("\n".join(lines)); open(f"{d}/result{'_' + a.name if a.batch else ''}.txt", "w").write("\n".join(lines) + "\n")
