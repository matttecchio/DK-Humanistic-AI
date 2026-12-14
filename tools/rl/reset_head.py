#!/usr/bin/env python3
"""reset_head.py IN.pt OUT.pt [--beta B]: re-initialise the policy head (pi) of a checkpoint, keeping the body, the value head
and the frames/games counters. With the advice bias (net.py beta) the fresh head makes the sampled policy follow the rule
player's advice about 75% of the time (beta 3, 8 presses) and explore around it, instead of the near-deterministic presses a
long-trained head has at states it never learnt (2026-12-07: the five-rivet moments sat at 17% through two curriculum steps).
The optimizer state is dropped (Adam restarts)."""
import sys, torch, torch.nn as nn
src, dst = sys.argv[1], sys.argv[2]
beta = float(sys.argv[sys.argv.index("--beta") + 1]) if "--beta" in sys.argv else None
ck = torch.load(src, map_location="cpu"); sd = ck["net"]
w = torch.empty_like(sd["pi.weight"]); nn.init.orthogonal_(w, 0.01); sd["pi.weight"] = w; sd["pi.bias"] = torch.zeros_like(sd["pi.bias"])
if beta is not None: sd["beta"] = torch.tensor(beta)
ck.pop("opt", None)
torch.save(ck, dst)
print(f"{dst}: policy head reset, beta {float(sd['beta']) if 'beta' in sd else 'absent'}, frames {ck.get('frames')}, games {ck.get('games')}")
