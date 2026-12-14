#!/usr/bin/env python3
"""death_fix.py NET DIR [--copies 12] (2026-12-13): the learned player's deaths analysed without a human reviewer (Matt: "Why is
there no way for you to review the deaths and find solutions?"). DIR (under native/starts) holds the states saved 1-10 s before
each death of a search run (search_eval.py --harvest DIR with HARVEST_EVERY 75, HARV_MIN 60, HARV_MAX 600). From every saved
moment of a death, the player's own play (the network, greedy) and 32 alternatives (each press held for 8 / 16 / 32 / 64
decisions, then the network) are played to the end of the board or --horizon decisions, with the dice re-rolled: 8 dice each, the
best --top again on --verify fresh dice against the player's own play on the same number. The earliest moment where an
alternative lives clearly more often (--gain) is where the game was lost, and that alternative is the fix.
Writes DIR/fixes.txt: per moment "GAME SECONDS_BACK STATE own_lived/n best=PRESS:HOLD lived/n" and a summary; the fixes are training
targets (state, press, hold)."""
import argparse, collections, os, sys, time
import numpy as np, torch
# (12-14) one thread: torch's default spun 8 threads on tiny batches and starved the game copies (the worker ran 4x slower)
torch.set_num_threads(1)
H = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, f"{H}/tools/rl")
from dkenv import DKEnv
from net import Net, masked

ap = argparse.ArgumentParser()
ap.add_argument("net"); ap.add_argument("dir")
ap.add_argument("--copies", type=int, default=12); ap.add_argument("--hidden", type=int, default=512)
ap.add_argument("--k", type=int, default=2); ap.add_argument("--delay", type=int, default=4)
ap.add_argument("--horizon", type=int, default=600, help="decisions (20 s at K=2); alive then counts as lived")
ap.add_argument("--dice", type=int, default=8); ap.add_argument("--top", type=int, default=4); ap.add_argument("--verify", type=int, default=32)
ap.add_argument("--holds", default="8,16,32,64"); ap.add_argument("--gain", type=float, default=0.25)
ap.add_argument("--games", type=int, default=0, help="only the first N deaths")
ap.add_argument("--start", type=int, default=0, help="skip the first N deaths (already in fixes.txt; appended to)")
a = ap.parse_args()
HL = [int(x) for x in a.holds.split(",")]
NAMES = ["wait", "left", "right", "up", "down", "jump", "jump left", "jump right"]

R = DKEnv(a.copies, k=a.k, delay=a.delay, label="f"); R.reset()
net = Net(R.nfeat, a.hidden); net.load_state_dict(torch.load(a.net, map_location="cpu")["net"], strict=False); net.eval()


def greedy(o):
    with torch.no_grad():
        t = torch.as_tensor(np.asarray(o, np.float32))
        return masked(net(t)[0], t).argmax(-1).numpy()


def run(jobs):
    """jobs: (state, press or None, hold). True where he is alive at the horizon or cleared the board."""
    res = [None] * len(jobs); q = collections.deque(range(len(jobs))); busy = {}
    while q or busy:
        for i, p in enumerate(R.procs):
            if i in busy or not q: continue
            j = q.popleft(); p.stdin.write(f"r {jobs[j][0]}\n"); busy[i] = [j, 0, None]
        pend = []
        for i in list(busy):
            d, rw, out, f = R._read(R.procs[i])
            if d: res[busy[i][0]] = out == "clear"; del busy[i]
            elif busy[i][1] >= a.horizon: res[busy[i][0]] = True; del busy[i]
            else: busy[i][2] = f; pend.append(i)
        if pend:
            acts = greedy([busy[i][2] for i in pend])
            for i, ac in zip(pend, acts):
                j, n, f = busy[i]; _, c, h = jobs[j]
                if c is not None and n < h and f[-8 + c] > 0.5: ac = c
                busy[i][1] += 1; R.procs[i].stdin.write(f"a {int(ac)}\n")
    return res


games = collections.defaultdict(list)
for fn in sorted(os.listdir(f"{H}/native/starts/{a.dir}")):
    if not fn.startswith("moments_"): continue
    w = fn[len("moments_"):-4]
    for l in open(f"{H}/native/starts/{a.dir}/{fn}"):
        gid, f, name = l.split(); games[(w, int(gid))].append((int(f), name))
keys = sorted(games)[a.start:a.games or None]
out = open(f"{H}/native/starts/{a.dir}/fixes.txt", "a" if a.start else "w")
t0 = time.time(); found = collections.Counter(); first_fix = []; kinds = collections.Counter()
for gi, key in enumerate(keys, 1):
    ms = sorted(games[key])
    last = ms[-1][0]
    fix = None
    # earliest first: the first moment with a clear fix is where the game was lost
    for f, name in ms:
        # the death is ~ HARV_MIN or more after the latest slot; seconds back are counted from the latest slot + 1 s
        back = (last - f) / 60 + 1
        cands = [(c, h) for c in range(8) for h in HL]
        jobs = [(name, c, h) for c, h in cands for _ in range(a.dice)]
        r = run(jobs)
        sc = [sum(r[i * a.dice:(i + 1) * a.dice]) for i in range(len(cands))]
        best = sorted(range(len(cands)), key=lambda i: -sc[i])[:a.top]
        jobs = [(name, None, 0)] * a.verify + [(name, *cands[i]) for i in best for _ in range(a.verify)]
        r = run(jobs)
        own = sum(r[:a.verify]); vs = [sum(r[a.verify * (k + 1):a.verify * (k + 2)]) for k in range(len(best))]
        k = int(np.argmax(vs)); c, h = cands[best[k]]
        line = f"{key[0]}_{key[1]} {back:.1f} {name} own {own}/{a.verify} best={NAMES[c]}:{h} {vs[k]}/{a.verify}"
        out.write(line + "\n"); out.flush(); print(line, flush=True)
        if (vs[k] - own) / a.verify >= a.gain:
            fix = (back, c, h, own, vs[k]); break
    if fix:
        found["fixed"] += 1; first_fix.append(fix[0]); kinds[(NAMES[fix[1]], fix[2])] += 1
    else:
        found["none"] += 1
    print(f"-- {gi}/{len(keys)} deaths: {dict(found)}; {time.time() - t0:.0f} s", flush=True)
summ = (f"summary: {len(keys)} deaths, a fix (+{a.gain:.0%} lived on {a.verify} fresh dice) for {found['fixed']}; seconds back of the earliest fix: "
        f"{collections.Counter(round(x) for x in first_fix).most_common()}; fixes: {kinds.most_common()}")
out.write(summ + "\n"); out.close(); print(summ)
