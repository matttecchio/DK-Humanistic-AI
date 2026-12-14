#!/usr/bin/env python3
"""ppo.py (2026-12-05): trains a rivet-board controller by self-play on dkh copies (tools/rl/dkenv.py, lua/env.lua) with PPO.
The policy is a small network: 55 features of what a human sees (Mario, hammer, rivets, timer, the five fireballs and their
movement, all 8 frames old) -> 8 presses, one every 4 frames. Writes runs/rl_NAME/log.txt (one line an update: frames, games,
clear rate of the last 500 games, mean return, frames a second), latest.pt / best.pt / ema.pt (an exponential moving average of the weights, --ema; the greedy policy of single checkpoints swings 15-25 points between saves, 12-07). --eval CKPT plays N games greedily on the
64 starts in turn and prints the clear rate (the honest number: no exploration).
Usage: ppo.py NAME [--n 16] [--remote host:count] [--hours H] [--resume runs/rl_X/latest.pt] | ppo.py NAME --eval CKPT --games 1000"""
import argparse, os, sys, time, collections, json
import numpy as np, torch, torch.nn as nn, torch.nn.functional as Fn
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dkenv import DKEnv, NACT, H
from net import Net, masked
sys.path.insert(0, f"{H}/tools")
import stats

ap = argparse.ArgumentParser()
ap.add_argument("name"); ap.add_argument("--n", type=int, default=16); ap.add_argument("--remote", default="")
ap.add_argument("--hours", type=float, default=1e9); ap.add_argument("--resume", default=""); ap.add_argument("--eval", default="")
ap.add_argument("--games", type=int, default=1000); ap.add_argument("--T", type=int, default=128); ap.add_argument("--lr", type=float, default=2.5e-4)
ap.add_argument("--gamma", type=float, default=0.997); ap.add_argument("--lam", type=float, default=0.95); ap.add_argument("--ent", type=float, default=0.01)
ap.add_argument("--epochs", type=int, default=4); ap.add_argument("--mb", type=int, default=512); ap.add_argument("--hidden", type=int, default=256)
ap.add_argument("--seed", type=int, default=1); ap.add_argument("--threads", type=int, default=2)
ap.add_argument("--sample", action="store_true", help="eval: draw presses from the policy instead of the likeliest one")
ap.add_argument("--trace", action="store_true", help="eval: print copy 0's position every 25 decisions")
ap.add_argument("--follow", action="store_true", help="eval: press what the rule player's advice features (v11, the 8 before the mask) say; checks the advice plays like the fast player")
ap.add_argument("--label", default="e", help="the copies' names on the website (e0.., the worker's runs use w)")
ap.add_argument("--moments", default="m5h", help="harvested mid-board states (native/starts/DIR/moments_*.txt) mixed into the starts; '' = fresh starts only")
ap.add_argument("--prefix", default="r5_", help="the 64 fresh starts: r5_ (level 5 rivets), r1_ (level 1), ...")
ap.add_argument("--maxleft", type=int, default=8, help="only moments with at most this many rivets left (native/starts/DIR/info.txt): a curriculum")
ap.add_argument("--minleft", type=int, default=0, help="eval: only moments with at least this many rivets left (a stage on its own, e.g. --minleft 2 --maxleft 2)")
ap.add_argument("--fresh", type=float, default=0.34, help="share of games from the 64 fresh starts (the rest from the moments)")
ap.add_argument("--ema", type=float, default=0.999, help="decay of the weight average saved as ema.pt (0.999 = about the last 1,000 updates)")
ap.add_argument("--delay", type=int, default=8, help="sight delay in frames (the human limit; agent.lua uses 8-9, but 4 on level 5 through params.levels[5].react)")
ap.add_argument("--k", type=int, default=4, help="frames between decisions (2026-12-05: 4 adds up to 3 frames of lag to the 8-frame sight delay; the rule player decides every frame)")
ap.add_argument("--expert", default="", help="(12-11) an .npz of the experts' decisions (tools/rl/expert_data.py: obs, act): each minibatch also fits the policy to their presses")
ap.add_argument("--bc", type=float, default=0.0, help="weight of the experts' cross-entropy beside the PPO loss")
a = ap.parse_args()
SAFE = float(os.getenv("ENV_SAFE", "0"))
torch.set_num_threads(a.threads); torch.manual_seed(a.seed); np.random.seed(a.seed)
D = f"{H}/runs/rl_{a.name}"; os.makedirs(D, exist_ok=True)
remote = [(h, int(c)) for h, c in (x.split(":") for x in a.remote.split(",") if x)]


def log(line):
    print(line, flush=True)
    with open(f"{D}/log.txt", "a") as f: f.write(line + "\n")


stats.ensure_ram(); grid = stats.grid_dir(); os.makedirs(grid, exist_ok=True)
if not a.eval:
    for fn in os.listdir(grid):
        if fn.startswith(a.label): os.remove(f"{grid}/{fn}")
def make_net(E, path=None):
    net = Net(E.nfeat, a.hidden)
    if (a.resume or a.eval) and not a.follow:
        sd = torch.load(path or a.resume or a.eval, map_location="cpu")["net"]; net.load_state_dict(sd, strict=False)
        if getattr(net, "sepv", False) and not any(k.startswith("vbody") for k in sd): net.vbody.load_state_dict(net.body.state_dict())
    return net

import glob, random
FRESH = [f"{a.prefix}{i:03d}" for i in range(64)]
MOMENTS = [l.split()[2] for fn in glob.glob(f"{H}/native/starts/{a.moments}/moments_*.txt") for l in open(fn)] if a.moments else []
if MOMENTS and (a.maxleft < 8 or a.minleft > 0):
    info = {l.split()[0]: int(l.split()[1]) for l in open(f"{H}/native/starts/{a.moments}/info.txt")}
    MOMENTS = [m for m in MOMENTS if a.minleft <= info.get(m, 8) <= a.maxleft]
srng = random.Random(a.seed + 7)
def pick_start(): return srng.choice(FRESH) if not MOMENTS or srng.random() < a.fresh else srng.choice(MOMENTS)
if a.eval:
    E = DKEnv(a.n, remote=remote, grid=grid, seed=a.seed, k=a.k, delay=a.delay, label="v")
    class Seq:
        def __init__(self): self.i = 0
        def randrange(self, n): v = self.i % n; self.i += 1; return v
    E.starts = [f"{a.prefix}{i:03d}" for i in range(64)]; E.rng = Seq(); E.starts = (lambda s=E.starts, q=E.rng: s[q.randrange(64)])   # the fresh starts in turn
    if a.fresh == 0 and MOMENTS: E.starts = pick_start   # (2026-12-05) --fresh 0 --maxleft N: judge a curriculum stage on its own moments
    # (12-07) --eval A.pt,B.pt,... makes the checkpoints vote: their masked probabilities are averaged before the choice
    obs = E.reset(); nets = [make_net(E, p) for p in a.eval.split(",")]; net = nets[0]; done_n = 0; outs = collections.Counter(); where = collections.Counter(); t0 = time.time(); steps = 0; lens = []; cur = np.zeros(E.n, int)
    while done_n < a.games:
        o = torch.as_tensor(obs)
        with torch.no_grad():
            if len(nets) == 1: logits, _ = net(o); logits = masked(logits, o)
            else: logits = (sum(torch.softmax(masked(m(o)[0], o), -1) for m in nets) / len(nets)).log()
        act = o[:, -16:-8].argmax(-1).numpy() if a.follow else torch.distributions.Categorical(logits=logits).sample().numpy() if a.sample else logits.argmax(-1).numpy()
        if a.trace and steps % 25 == 0: print(f"step {steps}: x {obs[0][0] * 256:.0f} y {obs[0][1] * 256:.0f} ladder {obs[0][2]:.0f} ham {obs[0][5]:.0f} rivets {obs[0][12:20].astype(int).tolist()} press {act[0]} p {torch.softmax(logits[0], -1).numpy().round(2).tolist()}")
        last = obs
        if steps == 0: conf = collections.Counter()
        if E.nfeat >= 114:
            adv = o[:, -16:-8].argmax(-1); hit = o[torch.arange(E.n), -8 + adv] < 0.5
            for i in torch.nonzero(hit).flatten().tolist(): conf[(int(adv[i]), min(range(5), key=lambda k: abs(obs[i][1] * 256 - (240 - 40 * k))) + 1, int(obs[i][0] * 256) // 8 * 8, int(obs[i][12:20].sum() + 0.5))] += 1
        if a.trace:
            if steps == 0: hist = [collections.deque(maxlen=int(os.environ.get("TRACE_N", 10))) for _ in range(E.n)]
            for i in range(E.n): hist[i].append(f"{obs[i][0] * 256:.0f},{obs[i][1] * 256:.0f}{'j' if obs[i][3] else ''}>{act[i]}")
        # (12-07) how much each game is played with a hammer in hand, by outcome
        if steps == 0: hamf = np.zeros(E.n, int); hams = collections.defaultdict(list)
        hamf += obs[:, 5] > 0.5
        obs, rew, done, ended = E.step(act); steps += 1; cur += 1
        for i, o in ended:
            outs[o] += 1; done_n += 1; lens.append(cur[i]); cur[i] = 0; hams[o].append(hamf[i]); hamf[i] = 0
            if a.trace and o != "fall": hist[i].clear()
            if o == "fall" and a.trace: print(f"fall: x {last[i][0] * 256:.0f} y {last[i][1] * 256:.0f} ladder {last[i][2]:.0f} jump {last[i][3]:.0f} hammer {int(last[i][5])} hole left {last[i][32] * 128:.0f} right {last[i][33] * 128:.0f} press {act[i]} rivets {last[i][12:20].astype(int).tolist()} last decisions (x,y[j]>press) {' '.join(hist[i])}"); hist[i].clear()
            if o != "clear": where[(o, int(last[i][12:20].sum() + 0.5), min(range(5), key=lambda k: abs(last[i][1] * 256 - (240 - 40 * k))) + 1, int(last[i][5]))] += 1   # (death, rivets left, girder, hammer)
            if a.trace and i == 0: print(f"copy 0: {o} after {lens[-1]} decisions")
    E.close()
    print("hammer: " + ", ".join(f"{o} games held it in {100 * np.mean([h > 0 for h in v]):.0f}%, {np.mean(v) * a.k / 60:.1f} s a game" for o, v in hams.items()))
    for fn in os.listdir(grid):
        if fn.startswith("v"): os.remove(f"{grid}/{fn}")
    line = f"eval {a.eval}{' sampled' if a.sample else ''}: {outs['clear']} of {done_n} cleared ({100 * outs['clear'] / done_n:.1f}%) {dict(outs)}, mean length {np.mean(lens) * a.k / 60:.1f} s, in {time.time() - t0:.0f} s"
    log(line); log("deaths (kind, rivets left, girder, hammer): " + ", ".join(f"{k} {v}" for k, v in where.most_common(16)))
    if E.nfeat >= 114: log(f"advice masked: {sum(conf.values())} of {steps * E.n} decisions; (advised press, girder, x, rivets left): " + ", ".join(f"{k} {v}" for k, v in conf.most_common(20)))
    sys.exit(0)

E = DKEnv(a.n, remote=remote, grid=grid, seed=a.seed, k=a.k, delay=a.delay, starts=pick_start, label=a.label)
N = E.n
obs = E.reset(); NFEAT = E.nfeat; net = make_net(E)
EXP = None
if a.expert:
    _z = np.load(a.expert); EXP = (torch.as_tensor(_z["obs"].astype(np.float32)), torch.as_tensor(_z["act"].astype(np.int64)))
    assert EXP[0].shape[1] == NFEAT, (EXP[0].shape, NFEAT); log(f"expert decisions: {len(EXP[1])}, weight {a.bc}")
opt = torch.optim.Adam(net.parameters(), lr=a.lr, eps=1e-5)
frames, games, updates, t0 = 0, 0, 0, time.time()
recent = collections.deque(maxlen=500); ret_hist = collections.deque(maxlen=500); len_hist = collections.deque(maxlen=500)
ep_ret = np.zeros(N); ep_len = np.zeros(N, int); best = -1.0
if a.resume:
    ck = torch.load(a.resume, map_location="cpu")
    if "opt" in ck:
        try: opt.load_state_dict(ck["opt"])
        except ValueError: log("optimizer state not loaded (the network gained a parameter); Adam starts fresh")
    frames, games, updates = ck.get("frames", 0), ck.get("games", 0), ck.get("updates", 0)
# (12-07) averaged weights: single checkpoints 13 minutes apart scored 35 / 49 / 24 on fresh boards, so the
# evaluated policy is the moving average of the weights, saved beside latest.pt as ema.pt.
ema = {kk: vv.detach().clone().float() for kk, vv in net.state_dict().items()}
log(f"start {a.name}: {N} copies, {NFEAT} features, T={a.T}, lr={a.lr}, gamma={a.gamma}, hidden={a.hidden}, k={a.k}, starts: 64 fresh ({a.fresh:.0%}) + {len(MOMENTS)} moments, resume={a.resume or '-'}")
B_obs = torch.zeros(a.T, N, NFEAT); B_act = torch.zeros(a.T, N, dtype=torch.long); B_logp = torch.zeros(a.T, N); B_rew = torch.zeros(a.T, N); B_done = torch.zeros(a.T, N); B_val = torch.zeros(a.T, N)
while time.time() - t0 < a.hours * 3600:
    for t in range(a.T):
        o = torch.as_tensor(obs)
        with torch.no_grad():
            logits, v = net(o); dist = torch.distributions.Categorical(logits=masked(logits, o)); act = dist.sample()
        nobs, rew, done, ended = E.step(act.numpy())
        # (12-09) ENV_SAFE=c: c off the reward for each decision that leaves him where a fireball could be within 8 or 16 frames
        # (the danger features for his own spot, env.lua v14 columns 100 and 105): experts stand near fireballs half as often
        if SAFE: rew = rew - SAFE * (np.asarray(nobs)[:, 100] + np.asarray(nobs)[:, 105]) * (1 - np.asarray(done, np.float32))
        B_obs[t] = o; B_act[t] = act; B_logp[t] = dist.log_prob(act); B_val[t] = v; B_rew[t] = torch.as_tensor(rew); B_done[t] = torch.as_tensor(done, dtype=torch.float32)
        ep_ret += rew; ep_len += 1; frames += N * a.k
        for i, out in ended:
            recent.append(out == "clear"); ret_hist.append(ep_ret[i]); len_hist.append(ep_len[i]); ep_ret[i] = 0; ep_len[i] = 0; games += 1
        obs = nobs
    with torch.no_grad(): _, last_v = net(torch.as_tensor(obs))
    adv = torch.zeros(a.T, N); gae = torch.zeros(N)
    for t in reversed(range(a.T)):
        nv = last_v if t == a.T - 1 else B_val[t + 1]
        delta = B_rew[t] + a.gamma * nv * (1 - B_done[t]) - B_val[t]
        gae = delta + a.gamma * a.lam * (1 - B_done[t]) * gae; adv[t] = gae
    ret = adv + B_val
    fo, fa, flp, fadv, fret = B_obs.reshape(-1, NFEAT), B_act.reshape(-1), B_logp.reshape(-1), adv.reshape(-1), ret.reshape(-1)
    fadv = (fadv - fadv.mean()) / (fadv.std() + 1e-8)
    idx = np.arange(a.T * N); pl = vl = el = bl = 0.0; k = 0
    for _ in range(a.epochs):
        np.random.shuffle(idx)
        for s in range(0, len(idx), a.mb):
            j = idx[s:s + a.mb]
            logits, v = net(fo[j]); dist = torch.distributions.Categorical(logits=masked(logits, fo[j])); lp = dist.log_prob(fa[j]); ratio = (lp - flp[j]).exp()
            p_loss = -torch.min(ratio * fadv[j], ratio.clamp(0.8, 1.2) * fadv[j]).mean()
            v_loss = 0.5 * (v - fret[j]).pow(2).mean(); ent = dist.entropy().mean()
            loss = p_loss + 0.5 * v_loss - a.ent * ent
            if EXP is not None:
                ej = torch.randint(0, len(EXP[0]), (a.mb,)); el_, _ = net(EXP[0][ej])
                b_loss = Fn.cross_entropy(masked(el_, EXP[0][ej]), EXP[1][ej]); loss = loss + a.bc * b_loss; bl += b_loss.item()
            opt.zero_grad(); loss.backward(); nn.utils.clip_grad_norm_(net.parameters(), 0.5); opt.step()
            pl += p_loss.item(); vl += v_loss.item(); el += ent.item(); k += 1
    updates += 1
    with torch.no_grad():
        for kk, vv in net.state_dict().items(): ema[kk].mul_(a.ema).add_(vv.float(), alpha=1 - a.ema)
    el_t = time.time() - t0
    cr = 100 * np.mean(recent) if recent else 0
    log(f"upd {updates} t={el_t / 60:.1f}m frames={frames} games={games} clear500={cr:.1f}% ret={np.mean(ret_hist) if ret_hist else 0:.2f} len={np.mean(len_hist) if len_hist else 0:.0f} fps={frames / el_t:,.0f} pl={pl / k:.3f} vl={vl / k:.3f} ent={el / k:.3f}" + (f" bc={bl / k:.3f}" if EXP is not None else ""))
    if updates % 10 == 0:
        ck = {"net": net.state_dict(), "opt": opt.state_dict(), "frames": frames, "games": games, "updates": updates}
        torch.save(ck, f"{D}/latest.pt")
        torch.save({"net": ema, "frames": frames, "games": games, "updates": updates}, f"{D}/ema.pt")
        if len(recent) >= 300 and cr > best: best = cr; torch.save(ck, f"{D}/best.pt")
E.close()
