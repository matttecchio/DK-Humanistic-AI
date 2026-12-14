#!/usr/bin/env python3
"""value_model.py LABELS.jsonl [--margin 0.2]: the value map's pilot (2026-11-26). From the labelled moments (value_labels.py), a
model per action from the board at the moment to that action's survival (gradient-boosted trees, scikit-learn), judged out of
sample (5 folds): if he followed the model's best action whenever it predicts a gain over his own play of MARGIN or more, how often
would that fire, and what would the real (held-out) survival be, against his own? That's the decision: build the map into the
player, or not. Run with the project's venv: .venv/bin/python tools/value_model.py runs/hv1/labels.jsonl"""
import argparse, json, collections
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.model_selection import KFold
ap = argparse.ArgumentParser(); ap.add_argument("labels"); ap.add_argument("--margin", type=float, default=0.2)
a = ap.parse_args()
FY = [240, 200, 160, 120, 80]
ACTS = ["own", "left", "right", "up", "down", "jump left", "jump right"]
RIV = ['2L', '2R', '3L', '3R', '4L', '4R', '5L', '5R']
def girder_of(y): return min(range(5), key=lambda i: abs(y - FY[i])) + 1
def features(take):
    parts = take.split("|")
    head, *rest = parts[0].split(";")
    mx, my, lad, jmp = map(int, head.split(",")[:4])
    fires = [tuple(map(int, q[1:].split(","))) for q in rest if q.startswith("f")]
    heads = {}; gone = set(); ham = 0
    if "rv" in parts:
        i = parts.index("rv")
        for q in parts[i + 1].split(";"):
            try: fx, fy, vx, vy = q.split(","); heads[(int(fx), int(fy))] = (float(vx), float(vy))
            except ValueError: pass
        if len(parts) > i + 2: gone = set(parts[i + 2].split(",")) - {""}
        if len(parts) > i + 3:
            try: ham = int(parts[i + 3])
            except ValueError: ham = 0
    mg = girder_of(my)
    v = [mx, my, lad, jmp, mg, abs(my - FY[mg - 1]), ham, len(fires)]
    v += [1 if r in gone else 0 for r in RIV]
    fs = sorted(fires, key=lambda p: abs(p[0] - mx))
    for k in range(5):
        if k < len(fs):
            fx, fy = fs[k]; vx, vy = heads.get((fx, fy), (0.0, 0.0)); fg = girder_of(fy)
            v += [fx - mx, fy - my, fg - mg, vx, vy, 1 if abs(fy - FY[fg - 1]) > 3 else 0, 1 if (fx - mx) * vx < 0 else 0]
        else: v += [999, 999, 9, 0, 0, 0, 0]
    # counts by girder relative to his and by side
    for dg in (-2, -1, 0, 1, 2):
        for side in (-1, 1):
            v.append(sum(1 for fx, fy in fires if girder_of(fy) - mg == dg and (1 if fx >= mx else -1) == side))
    return v
rows = [json.loads(l) for l in open(a.labels)]
rows = [r for r in rows if all(act in r["acts"] for act in ACTS)]
X = np.array([features(r["take"]) for r in rows], dtype=float)
Y = np.array([[r["acts"][act] for act in ACTS] for r in rows])
n = len(rows); print(f"{n} moments, {X.shape[1]} features; mean survival by action: " + ", ".join(f"{act} {100 * Y[:, i].mean():.1f}%" for i, act in enumerate(ACTS)))
pred = np.zeros_like(Y)
for tr, te in KFold(5, shuffle=True, random_state=1).split(X):
    for i in range(len(ACTS)):
        m = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=20, random_state=1).fit(X[tr], Y[tr, i])
        pred[te, i] = m.predict(X[te])
own = Y[:, 0]
print(f"out of sample: predicting his own play's survival, mean abs error {np.abs(pred[:, 0] - own).mean():.3f} (a constant would give {np.abs(own.mean() - own).mean():.3f})")
for margin in (0.1, 0.15, 0.2, 0.3, 0.4):
    gain_pred = pred[:, 1:].max(axis=1) - pred[:, 0]
    best = pred[:, 1:].argmax(axis=1) + 1
    fire = gain_pred >= margin
    if fire.sum() == 0: print(f"margin {margin:.2f}: never fires"); continue
    real_follow = Y[np.arange(n), best][fire].mean(); real_own = own[fire].mean()
    print(f"margin {margin:.2f}: fires at {100 * fire.mean():.1f}% of moments ({fire.sum()}); there his own play lives {100 * real_own:.1f}%, the model's action {100 * real_follow:.1f}%  -> net {100 * (real_follow - real_own) * fire.mean():+.2f} points of survival over all moments")
# the oracle for comparison
print(f"hindsight (the best action every time): {100 * Y[:, 1:].max(axis=1).mean():.1f}% vs his own {100 * own.mean():.1f}%; the action-value gap over 25 points in {100 * ((Y[:, 1:].max(axis=1) - own) >= 0.25).mean():.1f}% of moments")
