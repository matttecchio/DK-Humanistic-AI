#!/usr/bin/env python3
"""clone.py NAME DATA.npz [--epochs 8] [--lr 1e-3] [--hidden 256]: behaviour cloning. Fits the network's presses to the fast
player's (cross-entropy) and its value to the discounted returns of those games (tools/rl/collect.py data), holding out 5% of
the games. Saves runs/rl_NAME/latest.pt, which ppo.py --eval plays and ppo.py --resume improves on."""
import argparse, os, sys, time
import numpy as np, torch, torch.nn as nn, torch.nn.functional as Fn
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from net import Net, NACT, masked
H = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ap = argparse.ArgumentParser(); ap.add_argument("name"); ap.add_argument("data"); ap.add_argument("--epochs", type=int, default=8); ap.add_argument("--lr", type=float, default=1e-3)
ap.add_argument("--hidden", type=int, default=256); ap.add_argument("--bs", type=int, default=4096); ap.add_argument("--threads", type=int, default=6); ap.add_argument("--vcoef", type=float, default=0.5)
a = ap.parse_args(); torch.set_num_threads(a.threads); torch.manual_seed(1)
D = f"{H}/runs/rl_{a.name}"; os.makedirs(D, exist_ok=True)
z = np.load(a.data); X = torch.as_tensor(z["feats"].astype(np.float32)); Y = torch.as_tensor(z["acts"].astype(np.int64)); R = torch.as_tensor(z["rets"]); gid = z["gid"]
games = np.unique(gid); rng = np.random.default_rng(1); hold = set(rng.choice(games, max(1, len(games) // 20), replace=False).tolist())
val = torch.as_tensor(np.array([g in hold for g in gid])); tr = ~val
Xt, Yt, Rt, Xv, Yv, Rv = X[tr], Y[tr], R[tr], X[val], Y[val], R[val]
print(f"{len(Xt)} training samples, {len(Xv)} held out ({len(hold)} games); presses {np.bincount(Y.numpy(), minlength=NACT).tolist()}; return mean {R.mean():.2f}", flush=True)
net = Net(X.shape[1], a.hidden); opt = torch.optim.Adam(net.parameters(), lr=a.lr)
sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, a.epochs * ((len(Xt) + a.bs - 1) // a.bs))
t0 = time.time()
for ep in range(a.epochs):
    net.train(); perm = torch.randperm(len(Xt)); tl = 0.0; k = 0
    for s in range(0, len(Xt), a.bs):
        j = perm[s:s + a.bs]; logits, v = net(Xt[j]); logits = masked(logits, Xt[j])
        loss = Fn.cross_entropy(logits, Yt[j]) + a.vcoef * Fn.mse_loss(v, Rt[j])
        opt.zero_grad(); loss.backward(); opt.step(); sched.step(); tl += loss.item(); k += 1
    net.eval()
    with torch.no_grad():
        lv, vv = net(Xv); lv = masked(lv, Xv); acc = (lv.argmax(-1) == Yv).float().mean().item(); vmse = Fn.mse_loss(vv, Rv).item()
        lt, _ = net(Xt[:200000]); lt = masked(lt, Xt[:200000]); acct = (lt.argmax(-1) == Yt[:200000]).float().mean().item()
    print(f"epoch {ep + 1}: loss {tl / k:.3f}, press accuracy train {100 * acct:.1f}% held-out {100 * acc:.1f}%, value mse {vmse:.2f}, {time.time() - t0:.0f} s", flush=True)
torch.save({"net": net.state_dict(), "frames": 0, "games": 0, "updates": 0}, f"{D}/latest.pt")
print(f"saved {D}/latest.pt")
