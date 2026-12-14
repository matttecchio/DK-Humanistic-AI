#!/usr/bin/env python3
"""search_eval.py (2026-12-08): the learned player with a dice-blind search at decision time, as an evaluation (no training).

Main copies play fresh level-5 rivet boards with a trained policy (greedy), saving their machine state at every decision
(env.lua v15, SRCH_SAVE). At a risky decision (one of the danger features is on, env.lua ENV_DANGER) the press the policy wants
is tried in rollout copies: each starts from the state of DELAY frames ago (what he saw), with the dice re-rolled (env.lua does
that on every start: no RNG is read), plays the presses already made since then, holds the tried press for --hold frames and
then lets the policy play greedily for --horizon decisions. If every die lives, the press stands; otherwise every other press
the controls allow is tried the same way and the one that lives most often is taken when it beats the policy's own by --margin
dice. The same human limits as the rule player's dice-blind rollout (rivets.lua riv_roll): the engine is the game's own,
the luck is not read.

  ENV_DANGER=1 python3 tools/rl/search_eval.py --eval runs/rl_rl61/ema_120.pt --games 200 --main 4 --roll 12
"""
import argparse, collections, os, sys, time
import numpy as np, torch
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dkenv import DKEnv, H
from net import Net, masked
sys.path.insert(0, f"{H}/tools")
import stats

ap = argparse.ArgumentParser()
ap.add_argument("--eval", required=True); ap.add_argument("--games", type=int, default=200)
ap.add_argument("--main", type=int, default=4); ap.add_argument("--roll", type=int, default=12)
ap.add_argument("--dice", type=int, default=6); ap.add_argument("--hold", type=int, default=4, help="decisions the tried press is made (where the controls allow it)")
ap.add_argument("--back", type=int, default=30, help="decisions back the copies restart from (their sight ring fills on the presses already made)")
ap.add_argument("--horizon", type=int, default=60, help="decisions the policy plays after the tried press")
ap.add_argument("--margin", type=int, default=2, help="dice a press must live more often than the policy's own to replace it")
ap.add_argument("--k", type=int, default=2); ap.add_argument("--delay", type=int, default=4); ap.add_argument("--hidden", type=int, default=512)
ap.add_argument("--fid", action="store_true", help="fidelity check: search the policy's own press only, never change it, and compare the rollouts' survival with the real game's over the same horizon")
ap.add_argument("--keepdice", action="store_true", help="debug: rollouts keep the game's dice, so a faithful restart replays the real game exactly")
ap.add_argument("--off", action="store_true", help="no search: the same main copies and gate, the policy alone (the baseline)")
ap.add_argument("--holds", default="", help="(12-09) whole moves: extra hold lengths (decisions, e.g. 8) tried for every allowed press, the policy's own included, beside the one-decision presses")
ap.add_argument("--recheck", action="store_true", help="(12-09) search during a whole move too: the move's rest is the press tried first, and a better alternative ends it")
ap.add_argument("--gateall", action="store_true", help="search every decision with a choice, not only those where a danger feature is on")
ap.add_argument("--vidrec", help="dir: the main games save the last 12 s of video RAM before each death there (env.lua VIDREC; tools/rl/vid_render.py draws them)")
ap.add_argument("--harvest", help="save the main games' states 1.5-5 s before each death and each trap (every press tried lived on --trap dice or fewer) into native/starts/DIR, a moment set for training (env.lua v16)")
ap.add_argument("--trap", type=int, default=2)
ap.add_argument("--confirm", type=int, default=0, help="(12-10) a second look: the best --top alternatives that beat the policy's press get this many fresh dice, and one is taken only if it beats it on those alone (the best of many on 8 dice is flattered by luck)")
ap.add_argument("--top", type=int, default=3)
ap.add_argument("--value", type=float, default=0, help="(12-10) score each rollout by its discounted reward plus the network's value of where it ends (0 after a death), with this discount, instead of alive or not; a press must beat the policy's by margin / dice of the present value a die")
ap.add_argument("--deep", type=int, default=0, help="(12-10) at a trap (no press lived on more than --trap dice), also try two whole moves in a row: every allowed press held for each --holds length, then any press held this many decisions")
ap.add_argument("--log", help="save every searched decision (features, press taken, whether the search changed it) to this .npz, for training on the search's presses")
a = ap.parse_args()
torch.set_num_threads(2)
ACTS = [0, 1, 2, 4, 8, 16, 17, 18]
SUB = os.environ.get("SRCH_SUB", "srch")
# dkh keeps every state it has loaded in memory; the ring's files are rewritten all the time, so these are reread (dkh.cpp)
os.environ["DKH_NO_CACHE"] = f"/{SUB}/"
os.makedirs(f"{H}/native/starts/{SUB}", exist_ok=True)
stats.ensure_ram(); grid = stats.grid_dir(); os.makedirs(grid, exist_ok=True)

os.environ["SRCH_SAVE"] = SUB
if a.harvest: os.makedirs(f"{H}/native/starts/{a.harvest}", exist_ok=True); os.environ["HARVEST"] = a.harvest
if a.vidrec: os.makedirs(a.vidrec, exist_ok=True); os.environ["VIDREC"] = os.path.abspath(a.vidrec)
M = DKEnv(a.main, grid=grid, k=a.k, delay=a.delay, label="v")
seq = iter(range(10 ** 9))
M.starts = lambda: f"r5_{next(seq) % 64:03d}"
# which start each main copy is on (the rule advisor's frame count begins at the start's number, env.lua new_game)
START = {}
def _ng(p, _orig=M._new_game):
    while True:
        st = M._start(); START[id(p)] = int(st.split("_")[-1])
        p.stdin.write(f"r {st}\n")
        d, rw, out, f = M._read(p)
        if not d: return f
M._new_game = _ng
del os.environ["SRCH_SAVE"]; os.environ.pop("HARVEST", None); os.environ.pop("VIDREC", None)
if a.keepdice: os.environ["ENV_KEEP_DICE"] = "1"
R = DKEnv(a.roll, k=a.k, delay=a.delay, label="q")
os.environ.pop("ENV_KEEP_DICE", None)
obs = M.reset()
R.nfeat = M.nfeat
net = Net(M.nfeat, a.hidden); net.load_state_dict(torch.load(a.eval, map_location="cpu")["net"], strict=False); net.eval()
DCOL = slice(98, 113) if M.nfeat >= 129 else None
if DCOL is None: sys.exit("needs the danger features (ENV_DANGER=1, a 129-input network)")


def greedy(o):
    with torch.no_grad():
        t = torch.as_tensor(np.asarray(o, np.float32))
        return masked(net(t)[0], t).argmax(-1).numpy()


def value(o):
    with torch.no_grad():
        return net(torch.as_tensor(np.asarray(o, np.float32)))[1].numpy()


RO = collections.Counter()
def run_jobs(jobs, forced, holds=None):
    """jobs: list of (state name, pre string). Returns for each: True if he is alive (or cleared) at the horizon."""
    res = [None] * len(jobs); q = collections.deque(range(len(jobs))); busy = {}
    # (12-10) --value: each job's discounted reward so far and its discount, then its score
    global GV
    GV = [0.0] * len(jobs); gd = {}; vend = []
    while q or busy:
        for i, p in enumerate(R.procs):
            if i in busy or not q: continue
            j = q.popleft(); name, pre = jobs[j]
            p.stdin.write(f"r {name} P{pre}\n")
            busy[i] = [j, 0, None, forced[j], holds[j] if holds else a.hold]; gd[j] = [0.0, 1.0]
        # read one line from each busy copy, then answer all of them with one network call
        pend = []
        for i in list(busy):
            d, rw, out, f = R._read(R.procs[i])
            j = busy[i][0]
            if a.value and busy[i][1] > 0: gd[j][0] += gd[j][1] * rw; gd[j][1] *= a.value
            if d:
                GV[j] = gd[j][0]
                res[busy[i][0]] = out == "clear"; RO[(out, min(busy[i][1], 60) // 10 * 10)] += 1; del busy[i]
            elif busy[i][1] >= a.horizon:
                res[busy[i][0]] = True; del busy[i]
                if a.value: vend.append((j, f))
            else:
                busy[i][2] = f; pend.append(i)
        if pend:
            acts = greedy([busy[i][2] for i in pend])
            for i, ac in zip(pend, acts):
                fa = busy[i][3]
                # a two-move job: (first press, its length, second press)
                if isinstance(fa, tuple): fa = fa[0] if busy[i][1] < fa[1] else fa[2]
                if busy[i][1] < busy[i][4] and busy[i][2][-8 + fa] > 0.5: ac = fa
                busy[i][1] += 1; R.procs[i].stdin.write(f"a {int(ac)}\n")
    if vend:
        vs = value([f for j, f in vend])
        for (j, f), v in zip(vend, vs): GV[j] = gd[j][0] + gd[j][1] * float(v)
    # the copies that finished a job mid-game are cut off by the next job's "r"; at the end they idle mid-game
    return res


hist = [collections.deque(maxlen=40) for _ in range(M.n)]
dec = np.zeros(M.n, int)
done_n = 0; outs = collections.Counter(); searched = 0; changed = 0; t0 = time.time(); lens = []; cur = np.zeros(M.n, int)
idle = set(); pending = [[] for _ in range(M.n)]; fid = collections.Counter(); LOG = []
# (12-08) for each main copy the last searched decision: (decision, dice the policy's press lived, dice the press made lived)
last = {}; DEATH = collections.Counter()
# (12-08) every search of the current game per main copy: (decision, dice the policy's press lived), printed for each death
hist_s = collections.defaultdict(list); traps = 0
plan = {}; moves = 0
# (12-10) the second move of a two-move plan, started when the first ends
plan2 = {}; deeps = 0; deept = 0
while done_n < a.games:
    act = greedy(obs); own_act = act.copy()
    for i in list(plan):
        if plan[i][1] <= 0 and i in plan2: plan[i] = plan2.pop(i)
        if plan[i][1] <= 0: del plan[i]; continue
        if obs[i, -8 + plan[i][0]] > 0.5: act[i] = plan[i][0]
        plan[i][1] -= 1
    gated = [i for i in range(M.n) if not a.off and (a.recheck or i not in plan) and dec[i] >= a.back and (a.gateall or obs[i, DCOL].max() > 0.5) and obs[i, -8:].sum() > 1.5]
    if gated:
        searched += len(gated)
        # the state saved at decision dec - back (frame a.k * (dec - back + 1) of the game), then the presses made since
        def pre_for(i):
            F = a.k * (dec[i] - a.back + 1)
            return "".join(chr(48 + ACTS[x]) * a.k for x in list(hist[i])[-a.back:]) + f":{F}:{START[id(M.procs[i])] + F}:{a.back * a.k - a.delay}"
        name = {i: f"{SUB}/v{i}_{(dec[i] - a.back + 1) % 40}" for i in gated}
        jobs = [(name[i], pre_for(i)) for i in gated for _ in range(a.dice)]
        r1 = run_jobs(jobs, [act[i] for i in gated for _ in range(a.dice)], [plan[i][1] + 1 if i in plan and act[i] == plan[i][0] else a.hold for i in gated for _ in range(a.dice)])
        own = {i: sum(r1[n * a.dice:(n + 1) * a.dice]) for n, i in enumerate(gated)}
        if a.value:
            g1 = GV; vnow = dict(zip(gated, value(obs[gated])))
            ownv = {i: sum(g1[n * a.dice:(n + 1) * a.dice]) for n, i in enumerate(gated)}
        if a.fid:
            for i in gated: pending[i].append((dec[i], own[i]))
        need = [] if a.fid else [i for i in gated if own[i] < a.dice]
        HL = [int(h) for h in a.holds.split(",") if h]
        cands = {i: [(c, a.hold) for c in range(8) if obs[i, -8 + c] > 0.5 and c != act[i]] + [(c, h) for h in HL for c in range(8) if obs[i, -8 + c] > 0.5] for i in need}
        jobs2 = [(name[i], pre_for(i)) for i in need for c in cands[i] for _ in range(a.dice)]
        r2 = run_jobs(jobs2, [c for i in need for c, h in cands[i] for _ in range(a.dice)], [h for i in need for c, h in cands[i] for _ in range(a.dice)]) if jobs2 else []
        for i in gated: last[i] = (dec[i], own[i], own[i]); hist_s[i].append((int(dec[i]), int(own[i])))
        k = 0; score = {}
        for i in need:
            score[i] = []
            for c, h in cands[i]:
                score[i].append((sum(GV[k:k + a.dice]) if a.value else sum(r2[k:k + a.dice]), c, h)); k += a.dice
        if a.confirm:
            # the alternatives that beat the policy's press, best first; each gets --confirm fresh dice, scaled to --dice for the margin
            top = {i: sorted([x for x in score[i] if x[0] >= own[i] + a.margin], key=lambda x: -x[0])[:a.top] for i in need}
            j3 = [(i, x) for i in need for x in top[i]]
            r3 = run_jobs([(name[i], pre_for(i)) for i, x in j3 for _ in range(a.confirm)], [x[1] for i, x in j3 for _ in range(a.confirm)], [x[2] for i, x in j3 for _ in range(a.confirm)]) if j3 else []
            score = {i: [] for i in need}
            for n, (i, x) in enumerate(j3): score[i].append((sum(r3[n * a.confirm:(n + 1) * a.confirm]) * a.dice / a.confirm, x[1], x[2]))
        for i in need:
            best, bl = None, -1
            for lv, c, h in score[i]:
                if lv > bl: best, bl = (c, h), lv
            if best is not None and (bl >= ownv[i] + a.margin * max(float(vnow[i]), 0.5) if a.value else bl >= own[i] + a.margin):
                changed += 1; act[i] = best[0]; last[i] = (dec[i], own[i], bl); plan.pop(i, None); plan2.pop(i, None)
                # a whole move is carried on in the real game: the press is made for the next h - 1 decisions where the controls allow it
                if best[1] > 1: plan[i] = [best[0], best[1] - 1]; moves += 1
            if a.harvest and max(own[i], bl) <= a.trap: traps += 1; M.procs[i].stdin.write("h 0\n")
        trapped = [i for i in need if a.deep and max(own[i], max([x[0] for x in score[i]], default=-1)) <= a.trap]
        if trapped:
            deept += len(trapped)
            c2s = {i: [(c, h, c2) for h in HL for c in range(8) if obs[i, -8 + c] > 0.5 for c2 in range(8)] for i in trapped}
            j4 = [(i, x) for i in trapped for x in c2s[i]]
            r4 = run_jobs([(name[i], pre_for(i)) for i, x in j4 for _ in range(a.dice)], [x for i, x in j4 for _ in range(a.dice)], [x[1] + a.deep for i, x in j4 for _ in range(a.dice)])
            for n, (i, x) in enumerate(j4):
                lv = sum(r4[n * a.dice:(n + 1) * a.dice]); score[i].append((lv, x, 0))
            for i in trapped:
                bx, bv = max(((x, lv) for lv, x, _ in score[i] if isinstance(x, tuple)), key=lambda y: y[1])
                if bv >= max(own[i], max((lv for lv, x, _ in score[i] if not isinstance(x, tuple)), default=-1)) + a.margin:
                    changed += 1; deeps += 1; act[i] = bx[0]; last[i] = (dec[i], own[i], bv)
                    plan[i] = [bx[0], bx[1] - 1]; plan2[i] = [bx[2], a.deep]
        if a.log:
            for i in gated: LOG.append((obs[i].copy(), int(act[i]), bool(act[i] != own_act[i])))
    for i in range(M.n): hist[i].append(int(act[i]))
    obs, rew, done, ended = M.step(act); dec += 1; cur += 1
    for i in range(M.n):
        while pending[i] and dec[i] - pending[i][0][0] >= a.horizon: fid[(pending[i][0][1], True)] += 1; pending[i].pop(0)
    for i, o in ended:
        for d0, ow in pending[i]: fid[(ow, o == "clear" or dec[i] - d0 >= a.horizon)] += 1
        pending[i] = []
        if o != "clear":
            if i in last and dec[i] - last[i][0] <= a.horizon: DEATH[(o, int(min(dec[i] - last[i][0], 30)) // 5 * 5, int(last[i][2]))] += 1
            else: DEATH[(o, "no search", -1)] += 1
        if o != "clear" and hist_s[i]:
            print(f"death {o} at {dec[i]}: " + " ".join(f"{d}:{w}" for d, w in hist_s[i] if dec[i] - d <= 90), flush=True)
        last.pop(i, None); hist_s.pop(i, None); plan.pop(i, None); plan2.pop(i, None)
        outs[o] += 1; done_n += 1; dec[i] = 0; hist[i].clear(); lens.append(cur[i]); cur[i] = 0
        if done_n % 20 == 0:
            print(f"{done_n} games: {outs['clear']} cleared ({100 * outs['clear'] / done_n:.1f}%), searched {searched}, changed {changed}, {time.time() - t0:.0f} s", flush=True)
M.close(); R.close()
if a.log and LOG: np.savez_compressed(a.log, obs=np.array([x[0] for x in LOG], np.float32), act=np.array([x[1] for x in LOG]), changed=np.array([x[2] for x in LOG]))
print("deaths (kind, decisions since the last search, dice the press made lived): " + ", ".join(f"{k} {v}" for k, v in sorted(DEATH.items(), key=lambda x: -x[1])))
print("rollout endings (outcome, decisions in): " + ", ".join(f"{k} {v}" for k, v in sorted(RO.items())))
if a.fid:
    for ow in range(a.dice + 1):
        lv, dd = fid[(ow, True)], fid[(ow, False)]
        if lv + dd: print(f"fidelity: {ow} of {a.dice} dice lived in the rollouts -> the real game lived {lv} of {lv + dd} ({100 * lv / (lv + dd):.0f}%)")
for fn in os.listdir(grid):
    if fn.startswith("v"): os.remove(f"{grid}/{fn}")
print(f"search {'off' if a.off else 'on'} {a.eval}: {outs['clear']} of {done_n} cleared ({100 * outs['clear'] / done_n:.1f}%) {dict(outs)}, "
      f"mean length {np.mean(lens) * a.k / 60:.1f} s; searched {searched} decisions, changed {changed} ({moves} whole moves, {deeps} two-move plans of {deept} tried), traps {traps}; dice {a.dice} hold {a.hold} "
      f"horizon {a.horizon} margin {a.margin}; {time.time() - t0:.0f} s")
