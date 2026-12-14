#!/usr/bin/env python3
"""decision_diff.py BATCH [--back 90]: for each death the escape measurement found escapable BACK frames before (runs/BATCH/escape.json),
what he saw and chose at that moment against the move that robustly lived. His own play is replayed (fast) to the moment and his
whole option list printed there: each option's first possible contact (frames; nil = none within his look-ahead) and the share
of imagined futures that touch him. Output: runs/BATCH/decision_diff.txt"""
import argparse, json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ap = argparse.ArgumentParser(); ap.add_argument("batch"); ap.add_argument("--back", type=int, default=90); ap.add_argument("--ids")
a = ap.parse_args()
stats.use_starts(a.batch)
games = {g["id"]: g for g in stats.load(a.batch, inputs=True)}
esc = json.load(open(f"{H}/runs/{a.batch}/escape.json"))
rows = [(int(k.split(":")[0]), v) for k, v in esc.items() if k.endswith(f":{a.back}") and v["escapable"]]
if a.ids: rows = [(i, v) for i, v in rows if str(i) in a.ids.split(",")]
tmp = os.environ.get("CLAUDE_JOB_DIR", "/tmp") + "/tmp"
out_lines = []
for gid, v in rows:
    g = games[gid]; take = g["frames"] - a.back
    scen = f"{tmp}/dd_{gid}.txt"; open(scen, "w").write(f"{gid} {take} 0 {g['inp']}\n")
    env = dict(os.environ, DKH=H, MODE="scenario", SCEN=scen, START_ID="0", STEP="1", LAST="0", OUT=f"{tmp}/dd_{gid}.jsonl", PARAMS=f"{H}/lua/params.lua",
               WORKER="0", LEVEL="1", START_PREFIX="r1_", NO_INPUTS="1", FAST_FORCE="600", OPTSAT=str(take + 1), STOP_AFTER="30",
               DKX_ROMS=os.path.expanduser("~/dkx-build/DK-x86-AI/dkx/roms"), DKH_STATES=f"{H}/native/starts")
    r = subprocess.run([f"{H}/native/build/dkh", f"{H}/lua/agent.lua"], env=env, capture_output=True, text=True, timeout=900)
    opts = [l for l in r.stderr.splitlines() if l.startswith("OPTSAT")]
    head = f"\n== game {gid}, {a.back / 60:.1f} s before the death: the robust move was '{v['best']}' ({int(100 * v['best_p'])}% lived; his own play {int(100 * v['own'])}%); he died: {g.get('riv_why', '')}"
    out_lines.append(head); out_lines += ["  " + l for l in opts[:2]]
    print(head); print("\n".join("  " + l for l in opts[:2]), flush=True)
open(f"{H}/runs/{a.batch}/decision_diff.txt", "w").write("\n".join(out_lines) + "\n")
