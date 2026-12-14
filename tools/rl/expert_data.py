#!/usr/bin/env python3
"""expert_data.py OUT.npz FILE... (2026-12-11): the experts' decisions from env.lua's observe mode (OBSERVE=file under MAME playback
of their recordings): "d LEVEL ACT FEATURES" lines, "b ID LEVEL" / "e ID OUTCOME" around each rivet board. Keeps the boards they
cleared (--all keeps every one) and saves obs (N, NFEAT) float16 and act (N,) int8 for ppo.py --expert."""
import sys, collections, numpy as np
args = [x for x in sys.argv[1:] if not x.startswith("--")]; keep_all = "--all" in sys.argv
out, files = args[0], args[1:]
X, Y, n_b, n_k = [], [], 0, 0
for fn in files:
    cur, rows = None, []
    for l in open(fn):
        if l.startswith("b "): cur, rows = l.split()[1], []
        elif l.startswith("d ") and cur is not None:
            w = l.split(); rows.append((np.array(w[3:], np.float32), int(w[2])))
        elif l.startswith("e ") and cur is not None:
            n_b += 1
            if keep_all or l.split()[2] == "clear":
                n_k += 1; X += [r[0] for r in rows]; Y += [r[1] for r in rows]
            cur = None
X = np.stack(X).astype(np.float16); Y = np.array(Y, np.int8)
np.savez_compressed(out, obs=X, act=Y)
print(f"{n_k} of {n_b} boards kept, {len(Y)} decisions, {X.shape[1]} features; presses {np.bincount(Y, minlength=8).tolist()}")
