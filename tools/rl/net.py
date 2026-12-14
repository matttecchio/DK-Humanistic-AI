"""net.py: the learned player's network (shared by ppo.py and clone.py): 55 features -> 8 presses and a value."""
import copy, os, torch, torch.nn as nn
NMASK = 8


def masked(logits, obs):
    """the presses that do nothing right now (the last 8 features are 0) cannot be chosen"""
    return logits.masked_fill(obs[..., -NMASK:] < 0.5, -1e9)
NACT = 8


class Net(nn.Module):
    def __init__(self, nfeat, hidden=256):
        super().__init__()
        # (12-07) NET_LAYERS (default 2) hidden layers: a depth test for reading five fireballs at once
        layers = [nn.Linear(nfeat, hidden), nn.Tanh()]
        for _ in range(int(os.getenv("NET_LAYERS", "2")) - 1): layers += [nn.Linear(hidden, hidden), nn.Tanh()]
        self.body = nn.Sequential(*layers)
        self.pi = nn.Linear(hidden, NACT); self.v = nn.Linear(hidden, 1)
        # (12-07) NET_SEPV=1 gives the value its own body, so the value's gradients stop shaping the policy's trunk; an old
        # checkpoint starts it as a copy of the shared body (ppo.py make_net)
        self.sepv = bool(os.getenv("NET_SEPV"))
        if self.sepv: self.vbody = copy.deepcopy(self.body)
        nn.init.orthogonal_(self.pi.weight, 0.01); nn.init.zeros_(self.pi.bias)
        nn.init.orthogonal_(self.v.weight, 1.0); nn.init.zeros_(self.v.bias)
        # (2026-12-06) the rule player's advice (env.lua v11: 8 one-hot features before the mask, nfeat >= 114) can enter the
        # policy directly: beta times the advised press's one-hot is added to the logits, so with beta 3 the network follows the
        # advice unless it has learnt something ~20x more likely itself. beta starts at ADV_BETA (default 0 = the old network)
        # and is learnt like every other weight. Checkpoints without beta load with strict=False (ppo.py).
        self.adv = nfeat >= 114
        self.beta = nn.Parameter(torch.tensor(float(os.getenv("ADV_BETA", "0"))))
        # (12-07) ADV_BETA_FREEZE=1 keeps the advice bias where the checkpoint left it (the policy with the bias at 0 clears
        # 21% of fresh boards against 63 with it at 2.8: the head is mostly the advice; lowering a frozen bias makes it learn its own)
        if os.getenv("ADV_BETA_FREEZE"): self.beta.requires_grad_(False)
        # (12-10) NET_SET=1: the five fireball slots (columns 43-97, 11 each, nearest first, which reorders as they move) are also
        # read by one small network shared by every slot, pooled by sum and max, so a fireball means the same whichever slot it is
        # in. Its output is added to the first layer's input with zero weights, so a trained checkpoint plays as before at the start.
        self.set = bool(os.getenv("NET_SET")) and nfeat >= 98
        if self.set:
            self.fb = nn.Sequential(nn.Linear(11, 64), nn.Tanh(), nn.Linear(64, 64), nn.Tanh())
            self.fbout = nn.Linear(128, hidden); nn.init.zeros_(self.fbout.weight); nn.init.zeros_(self.fbout.bias)

    def forward(self, x):
        if self.set:
            fbs = x[..., 43:98].reshape(*x.shape[:-1], 5, 11)
            e = self.fb(fbs) * fbs[..., :1]
            z = self.body[0](x) + self.fbout(torch.cat([e.sum(-2), e.max(-2)[0]], -1))
            h = self.body[1:](z)
        else:
            h = self.body(x)
        logits = self.pi(h)
        if self.adv: logits = logits + self.beta * x[..., -16:-8]
        return logits, self.v(self.vbody(x) if self.sepv else h).squeeze(-1)
