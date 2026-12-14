#!/usr/bin/env python3
"""collect.py RUN [--games 3000] [--n 8] [--out runs/rl_data/RUN.npz]: imitation data from a batch's recorded games. Each game is
replayed through lua/env.lua ("r STATE PRESSES"), which writes what the learner would have seen at every decision frame and the
8-way press the fast player made over those 4 frames. The copies show on the website as c0, c1, ... Saves features (N, 55) float16, acts (N,) int8, returns (N,) float32
(discounted, gamma 0.997, with the environment's rewards), game ids and outcomes."""
import argparse, glob, json, os, subprocess, sys, threading, time
import numpy as np
H = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, f"{H}/tools")
import stats
ap = argparse.ArgumentParser(); ap.add_argument("run"); ap.add_argument("--games", type=int, default=3000); ap.add_argument("--n", type=int, default=8)
ap.add_argument("--out", default=""); ap.add_argument("--gamma", type=float, default=0.997); ap.add_argument("--prefix", default="r5_")
a = ap.parse_args()
out = a.out or f"{H}/runs/rl_data/{a.run}.npz"; os.makedirs(os.path.dirname(out), exist_ok=True)
games = [json.loads(l) for fn in sorted(glob.glob(f"{H}/runs/{a.run}/games_*.jsonl")) for l in open(fn)]
games = [g for g in games if g.get("inp")][:a.games]
stats.ensure_ram()
env = dict(os.environ, GRID=stats.grid_dir(), DKH=H, DKX_ROMS=os.path.expanduser("~/dkx-build/DK-x86-AI/dkx/roms"), DKH_STATES=f"{H}/native/starts", ENV_KEEP_DICE="1", DKH_LUA_ONLY="1")
lock = threading.Lock(); F, A, R, G, O = [], [], [], [], []; done = [0]


def worker(i, chunk):
    p = subprocess.Popen([f"{H}/native/build/dkh", f"{H}/lua/env.lua"], env=dict(env, WORKER=f"c{i}"), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
    for g in chunk:
        p.stdin.write(f"r {a.prefix}{g['start']:03d} {g['inp']}\n")
        feats, acts, rews = [], [], []; outcome = "-"
        while True:
            parts = p.stdout.readline().split()
            if not parts: raise RuntimeError("env ended")
            if parts[0] == "d": rews.append(float(parts[1])); acts.append(int(parts[2])); feats.append(np.array(parts[3:], np.float32))
            else:
                rews.append(float(parts[2])); outcome = parts[3]; break
        # returns: the reward after decision i is rews[i+1] (rews[0] came before the first decision)
        ret = np.zeros(len(feats), np.float32); g_ = 0.0
        for i in range(len(feats) - 1, -1, -1): g_ = rews[i + 1] + a.gamma * g_; ret[i] = g_
        with lock:
            F.extend(feats); A.extend(acts); R.extend(ret); G.extend([g["id"]] * len(feats)); O.append((g["id"], outcome, g["outcome"]))
            done[0] += 1
    p.stdin.close(); p.kill()


chunks = [games[i::a.n] for i in range(a.n)]
ths = [threading.Thread(target=worker, args=(i, c)) for i, c in enumerate(chunks)]
t0 = time.time()
for t in ths: t.start()
while any(t.is_alive() for t in ths):
    time.sleep(10); print(f"{done[0]} of {len(games)} games, {len(F)} samples, {time.time() - t0:.0f} s", flush=True)
for t in ths: t.join()
agree = sum(1 for _, o, rec in O if o == rec)
np.savez_compressed(out, feats=np.array(F, np.float16), acts=np.array(A, np.int8), rets=np.array(R, np.float32), gid=np.array(G, np.int32))
acts = np.array(A, np.int64); print(f"saved {out}: {len(F)} samples from {len(games)} games ({agree} outcomes agree with the record); presses: {np.bincount(acts, minlength=8).tolist()} in {time.time() - t0:.0f} s")
