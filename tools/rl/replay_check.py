#!/usr/bin/env python3
"""replay_check.py RUN [--n 5]: proves lua/env.lua scores and ends games as agent.lua does. Feeds the recorded presses of cleared
and lost games of a batch (runs/RUN/games_*.jsonl) frame by frame (ENV_K=1, raw masks) and compares the outcome and frame count
with the record; prints the reward total (rivets + girders + clear/death)."""
import glob, json, os, subprocess, sys
H = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
run = sys.argv[1]; n = int(sys.argv[2]) if len(sys.argv) > 2 else 5
games = [json.loads(l) for fn in sorted(glob.glob(f"{H}/runs/{run}/games_*.jsonl")) for l in open(fn)]
pick = [g for g in games if g["outcome"] == "clear"][:n] + [g for g in games if g["outcome"] == "died"][:n]
env = dict(os.environ, DKH=H, DKX_ROMS=os.path.expanduser("~/dkx-build/DK-x86-AI/dkx/roms"), DKH_STATES=f"{H}/native/starts", ENV_KEEP_DICE="1", ENV_K="1", DKH_LUA_ONLY="1")
p = subprocess.Popen([f"{H}/native/build/dkh", f"{H}/lua/env.lua"], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
ok = 0
for g in pick:
    p.stdin.write(f"r r5_{g['start']:03d}\n"); line = p.stdout.readline().split()
    total, f, out = 0.0, 0, "-"
    while True:
        f += 1
        m = ord(g["inp"][f - 1]) - 48 if f <= len(g["inp"]) else 0
        p.stdin.write(f"m {m}\n"); line = p.stdout.readline().split()
        total += float(line[2])
        if line[1] == "1": out = line[3]; break
        if f > len(g["inp"]) + 300: out = "never ended"; break
    same = out == g["outcome"] and abs(f - g["frames"]) <= 1
    ok += same
    print(f"game {g['id']} start {g['start']}: recorded {g['outcome']} at frame {g['frames']}, env {out} at frame {f}, reward {total:+.0f} {'OK' if same else 'DIFFERENT'}")
print(f"{ok} of {len(pick)} agree")
p.stdin.close(); p.kill()
