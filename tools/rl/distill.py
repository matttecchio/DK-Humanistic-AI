#!/usr/bin/env python3
"""distill.py (2026-12-08): teach the policy the presses the decision-time search chose (search_eval.py --log).

Every searched decision is a training row: the features and the press finally made. Most are the policy's own press (the search
kept it); the ones the search changed are weighted --wchg. A held-out tenth reports how often the new network picks the search's
press, on changed and kept rows. The advice bias stays where the checkpoint left it.

  python3 tools/rl/distill.py --init runs/rl_rl61/ema_120.pt --data runs/srch_logs/*.npz --out runs/rl_d1/d.pt
"""
import argparse, os, sys
import numpy as np, torch, torch.nn.functional as Fn
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from net import Net, masked

ap = argparse.ArgumentParser()
ap.add_argument("--init", required=True); ap.add_argument("--data", nargs="+", required=True); ap.add_argument("--out", required=True)
ap.add_argument("--hidden", type=int, default=512); ap.add_argument("--lr", type=float, default=1e-4); ap.add_argument("--epochs", type=int, default=4)
ap.add_argument("--wchg", type=float, default=5.0); ap.add_argument("--batch", type=int, default=512)
a = ap.parse_args()
torch.manual_seed(0); rng = np.random.default_rng(0)
ds = [np.load(p) for p in a.data]
X = np.concatenate([d["obs"] for d in ds]); Y = np.concatenate([d["act"] for d in ds]); C = np.concatenate([d["changed"] for d in ds])
idx = rng.permutation(len(X)); nv = len(X) // 10; va, tr = idx[:nv], idx[nv:]
X, Y, C = torch.as_tensor(X), torch.as_tensor(Y).long(), torch.as_tensor(C).bool()
net = Net(X.shape[1], a.hidden); net.load_state_dict(torch.load(a.init, map_location="cpu")["net"], strict=False)
net.beta.requires_grad_(False)
opt = torch.optim.Adam([p for p in net.parameters() if p.requires_grad], lr=a.lr)


def acc():
    with torch.no_grad():
        p = masked(net(X[va])[0], X[va]).argmax(-1) == Y[va]
    return f"changed rows {p[C[va]].float().mean():.3f} ({int(C[va].sum())}), kept rows {p[~C[va]].float().mean():.3f}"


print(f"{len(X)} rows, {int(C.sum())} changed; before: {acc()}")
for ep in range(a.epochs):
    perm = tr[rng.permutation(len(tr))]
    for s in range(0, len(perm), a.batch):
        b = torch.as_tensor(perm[s:s + a.batch])
        lg = masked(net(X[b])[0], X[b])
        w = torch.where(C[b], a.wchg, 1.0)
        loss = (Fn.cross_entropy(lg, Y[b], reduction="none") * w).sum() / w.sum()
        opt.zero_grad(); loss.backward(); opt.step()
    print(f"epoch {ep + 1}: {acc()}", flush=True)
os.makedirs(os.path.dirname(a.out), exist_ok=True)
torch.save({"net": net.state_dict()}, a.out)
print(f"saved {a.out}")
