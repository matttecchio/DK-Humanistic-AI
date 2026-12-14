#!/usr/bin/env python3
"""dkenv.py (2026-12-05): the rivet board as a vectorised learning environment. Each copy is a dkh process running lua/env.lua
(local, or on a worker over ssh), driven line by line. step(actions) returns features, rewards, dones and the outcomes of the
games that ended (a copy whose game ended has already started a new one, from a random start, and its features are the new
game's). Every copy publishes to the website like a batch worker (GRID). Run as a script: a speed test with random presses."""
import os, subprocess, sys, time, random
import numpy as np
H = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, f"{H}/tools")
from net import NACT


class DKEnv:
    def __init__(self, n, remote=None, starts=None, k=4, delay=8, grid=None, seed=0, label="e"):
        """n local copies; remote = list of (host, count) for copies on workers (the repo lives at ~/dkong-human there);
        starts: the saved states new games start from (names under native/starts, default the 64 level-5 starts r5_000..063),
        or a callable returning the next one."""
        self.rng = random.Random(seed)
        self.starts = starts or [f"r5_{i:03d}" for i in range(64)]
        self.procs = []
        env = dict(os.environ, DKH=H, DKX_ROMS=os.path.expanduser("~/dkx-build/DK-x86-AI/dkx/roms"), DKH_STATES=f"{H}/native/starts",
                   ENV_K=str(k), ENV_DELAY=str(delay), DKH_LUA_ONLY="1")
        if grid: env["GRID"] = grid
        w = 0
        for _ in range(n):
            e = dict(env, WORKER=f"{label}{w}"); w += 1
            self.procs.append(subprocess.Popen([f"{H}/native/build/dkh", f"{H}/lua/env.lua"], env=e, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1))
        for host, cnt in (remote or []):
            for _ in range(cnt):
                cmd = (f"cd dkong-human && DKH=$HOME/dkong-human DKX_ROMS=$HOME/dkx-build/DK-x86-AI/dkx/roms DKH_STATES=$HOME/dkong-human/native/starts "
                       f"ENV_K={k} ENV_DELAY={delay} DKH_LUA_ONLY=1 WORKER={label}{w} ./native/build/dkh lua/env.lua"); w += 1
                self.procs.append(subprocess.Popen(["ssh", "-o", "BatchMode=yes", host, cmd], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1))
        self.n = len(self.procs)
        self.frames = 0
        self.nfeat = None   # learnt from the first line the copies send

    def _start(self): return self.starts() if callable(self.starts) else self.rng.choice(self.starts)

    def _new_game(self, p):
        """starts a new game on copy p and returns its first features (a saved moment that is already over is skipped)"""
        while True:
            p.stdin.write(f"r {self._start()}\n")
            d, rw, out, f = self._read(p)
            if not d: return f

    def _read(self, p):
        line = p.stdout.readline()
        if not line: raise RuntimeError("an environment process ended")
        parts = line.split()
        return int(parts[1]), float(parts[2]), parts[3], np.array(parts[4:], dtype=np.float32)

    def reset(self):
        first = [self._new_game(p) for p in self.procs]
        self.nfeat = len(first[0])
        return np.array(first, np.float32)

    def step(self, actions):
        """actions: n ints 0-7. Returns obs (n, NFEAT), rewards (n,), dones (n,), outcomes (list of (copy, outcome) for ended games)."""
        for p, a in zip(self.procs, actions): p.stdin.write(f"a {int(a)}\n")
        obs = np.zeros((self.n, self.nfeat), np.float32); rew = np.zeros(self.n, np.float32); done = np.zeros(self.n, bool); outs = []
        for i, p in enumerate(self.procs):
            d, rw, out, f = self._read(p)
            rew[i] = rw; done[i] = d == 1
            if d:
                outs.append((i, out))
                obs[i] = self._new_game(p)
            else: obs[i] = f
        return obs, rew, done, outs

    def close(self):
        for p in self.procs:
            try: p.stdin.close(); p.kill()
            except Exception: pass


if __name__ == "__main__":
    import argparse, stats
    ap = argparse.ArgumentParser(); ap.add_argument("--n", type=int, default=8); ap.add_argument("--steps", type=int, default=3000); ap.add_argument("--remote", default="", help="host:count")
    a = ap.parse_args()
    remote = [(h, int(c)) for h, c in (x.split(":") for x in a.remote.split(",") if x)]
    stats.ensure_ram(); grid = stats.grid_dir()
    for fn in os.listdir(grid): os.remove(f"{grid}/{fn}")
    E = DKEnv(a.n, remote=remote, grid=grid)
    obs = E.reset(); print(f"{E.nfeat} features")
    t0 = time.time(); ended = {}
    for s in range(a.steps):
        obs, rew, done, outs = E.step(np.random.randint(0, NACT, E.n))
        for _, o in outs: ended[o] = ended.get(o, 0) + 1
    dt = time.time() - t0
    print(f"{E.n} copies, {a.steps} decisions each (4 frames): {E.n * a.steps * 4 / dt:,.0f} frames/s, {E.n * a.steps / dt:,.0f} decisions/s; games ended {ended} in {dt:.1f} s")
    E.close()
