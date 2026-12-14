#!/usr/bin/env python3
"""widen.py IN.pt OUT.pt NFEAT [--at POS] (2026-12-05): carries a trained network over to more input features. The new inputs get
zero weights (the network plays exactly as before until training uses them). They are inserted at POS (default: just before the
last 8, the action mask, which must stay last; the v9 route features sit at 38, after the geometry block). The optimiser state is dropped."""
import sys, torch
src, dst, nfeat = sys.argv[1], sys.argv[2], int(sys.argv[3])
ck = torch.load(src, map_location="cpu"); net = ck["net"]
w = net["body.0.weight"]; old = w.shape[1]; add = nfeat - old
pos = int(sys.argv[sys.argv.index("--at") + 1]) if "--at" in sys.argv else old - 8
net["body.0.weight"] = torch.cat([w[:, :pos], torch.zeros(w.shape[0], add), w[:, pos:]], 1)
torch.save({"net": net, "frames": ck.get("frames", 0), "games": ck.get("games", 0), "updates": ck.get("updates", 0)}, dst)
print(f"{old} -> {nfeat} inputs, {add} zero columns at {pos}")
