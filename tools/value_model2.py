#!/usr/bin/env python3
"""value_model2.py LABELS.jsonl: the value map on staged labels (value_stage.py; also runs on value_labels.py output). Two models,
judged out of sample (5 folds): (1) is his own play weak here (an alternative 30+ points better)? (2) where it is weak, which
alternative? An override fires when (1) is confident; the net gain charges a fire on a labelled moment the real difference, and a
fire on an unlabelled (safe) moment the alternative's average survival from the pilot minus his own: the honest value of building
the map into the player. Run with the project's venv: .venv/bin/python tools/value_model2.py runs/hv2/labels2.jsonl"""
import argparse, json, collections
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.model_selection import StratifiedKFold
ap = argparse.ArgumentParser(); ap.add_argument("labels"); ap.add_argument("--gap", type=float, default=0.3)
a = ap.parse_args()
FY = [240, 200, 160, 120, 80]
ALTS = ["left", "right", "up", "down", "jump left", "jump right"]
PILOT_MEAN = {"left": 0.435, "right": 0.555, "up": 0.962, "down": 0.960, "jump left": 0.955, "jump right": 0.946}   # (hv1, flat labels)
RIV = ['2L', '2R', '3L', '3R', '4L', '4R', '5L', '5R']
def girder_of(y): return min(range(5), key=lambda i: abs(y - FY[i])) + 1
def features(take):
    parts = take.split("|"); head, *rest = parts[0].split(";")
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
    v = [mx, my, lad, jmp, mg, abs(my - FY[mg - 1]), ham, len(fires), 1 if mx < 72 else 2 if mx < 184 else 3]
    v += [1 if r in gone else 0 for r in RIV]
    fs = sorted(fires, key=lambda p: abs(p[0] - mx) + 2 * abs(p[1] - my))
    for k in range(5):
        if k < len(fs):
            fx, fy = fs[k]; vx, vy = heads.get((fx, fy), (0.0, 0.0)); fg = girder_of(fy)
            v += [fx - mx, fy - my, fg - mg, vx, vy, 1 if abs(fy - FY[fg - 1]) > 3 else 0, 1 if (fx - mx) * vx < 0 else 0, abs(fx - mx) + 2 * abs(fy - my)]
        else: v += [999, 999, 9, 0, 0, 0, 0, 999]
    for dg in (-2, -1, 0, 1, 2):
        for side in (-1, 1):
            v.append(sum(1 for fx, fy in fires if girder_of(fy) - mg == dg and (1 if fx >= mx else -1) == side))
    # room on his girder: nearest fireball on it to the left and to the right
    same = [fx - mx for fx, fy in fires if girder_of(fy) == mg and abs(fy - FY[mg - 1]) <= 3]
    v += [min([d for d in same if d > 0], default=999), -max([d for d in same if d < 0], default=-999)]
    return v
rows = [json.loads(l) for l in open(a.labels)]
def own_of(r): return r["acts"]["own"] if "acts" in r else r["own1"]
def gap_of(r): return (max(r["acts"][k] for k in ALTS) - r["acts"]["own"]) if "acts" in r else 0.0
X = np.array([features(r["take"]) for r in rows], dtype=float)
own = np.array([own_of(r) for r in rows]); gap = np.array([gap_of(r) for r in rows]); labelled = np.array(["acts" in r for r in rows])
y = (gap >= a.gap).astype(int); n = len(rows)
print(f"{n} moments, {labelled.sum()} fully labelled, {y.sum()} weak (an alternative {a.gap * 100:.0f}+ points ahead); {X.shape[1]} features")
p_weak = np.zeros(n); pred_alt = np.array([""] * n, dtype=object)
for tr, te in StratifiedKFold(5, shuffle=True, random_state=1).split(X, y):
    clf = HistGradientBoostingClassifier(max_iter=400, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=10, class_weight="balanced", random_state=1).fit(X[tr], y[tr])
    p_weak[te] = clf.predict_proba(X[te])[:, 1]
    # which alternative: regress each alternative's survival on the fully labelled training rows
    lt = [i for i in tr if labelled[i]]
    preds = []
    for k in ALTS:
        m = HistGradientBoostingRegressor(max_iter=200, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=10, random_state=1).fit(X[lt], [rows[i]["acts"][k] for i in lt])
        preds.append(m.predict(X[te]))
    pred_alt[te] = [ALTS[j] for j in np.array(preds).argmax(axis=0)]
order = np.argsort(-p_weak)
print(f"ranking the moments by the model's 'weak here' score (out of sample): of the top 1% ({n // 100}), {y[order[:n // 100]].sum()} are truly weak ({y.sum()} in all); top 2%: {y[order[:n // 50]].sum()}; top 5%: {y[order[:n // 20]].sum()}; a random pick would give {y.mean() * 100:.1f}% of them")
print("if he followed the model's move whenever the score passes a threshold:")
for thr in (0.5, 0.7, 0.8, 0.9, 0.95, 0.98):
    fire = p_weak >= thr
    if not fire.any(): print(f"  score >= {thr:.2f}: never fires"); continue
    gain = 0.0
    for i in np.where(fire)[0]:
        alt = pred_alt[i]
        gain += (rows[i]["acts"][alt] - rows[i]["acts"]["own"]) if labelled[i] else (PILOT_MEAN[alt] - own[i])
    print(f"  score >= {thr:.2f}: fires at {fire.sum()} moments ({100 * fire.mean():.2f}%), {y[fire].sum()} truly weak; net {100 * gain / n:+.3f} points of survival per moment, {100 * gain / fire.sum():+.1f} per fire; moves: " + ", ".join(f"{k} {c}" for k, c in collections.Counter(pred_alt[fire]).most_common()))
SAFE = ["up", "down", "jump left", "jump right"]
print("fires limited to the cheap moves (up, down, the jumps), the model's score among them:")
for thr in (0.3, 0.5, 0.7, 0.8):
    fire = (p_weak >= thr) & np.isin(pred_alt, SAFE)
    if not fire.any(): print(f"  score >= {thr:.2f}: never fires"); continue
    gain = sum((rows[i]["acts"][pred_alt[i]] - rows[i]["acts"]["own"]) if labelled[i] else (PILOT_MEAN[pred_alt[i]] - own[i]) for i in np.where(fire)[0])
    print(f"  score >= {thr:.2f}: fires at {fire.sum()} moments ({100 * fire.mean():.2f}%), {y[fire].sum()} truly weak; net {100 * gain / n:+.3f} per moment, {100 * gain / fire.sum():+.1f} per fire")
print("per move at score >= 0.7: fires / truly weak / net per fire:")
for k in ALTS:
    fire = (p_weak >= 0.7) & (pred_alt == k)
    if not fire.any(): continue
    gain = sum((rows[i]["acts"][k] - rows[i]["acts"]["own"]) if labelled[i] else (PILOT_MEAN[k] - own[i]) for i in np.where(fire)[0])
    print(f"  {k:11s} {fire.sum():4d} / {y[fire].sum():3d} / {100 * gain / fire.sum():+.1f}")
hinted = np.array([r.get("hinted", False) for r in rows])
print(f"weak rate: danger-hinted moments {100 * y[hinted].mean():.2f}% ({hinted.sum()}), regular {100 * y[~hinted].mean():.2f}% ({(~hinted).sum()})")
import os
fires_path = os.path.join(os.path.dirname(a.labels), "fires.jsonl")
with open(fires_path, "w") as fo:
    for i in np.where((p_weak >= 0.7) & np.isin(pred_alt, SAFE))[0]:
        fo.write(json.dumps({"id": rows[i]["id"], "f": rows[i]["f"], "alt": pred_alt[i], "score": round(float(p_weak[i]), 3), "labelled": bool(labelled[i]), "own": float(own[i]), "gain": (rows[i]["acts"][pred_alt[i]] - rows[i]["acts"]["own"]) if labelled[i] else None}) + "\n")
print(f"the cheap-move fires at score >= 0.7 written to {fires_path}")
print(f"hindsight ceiling: {100 * np.clip(gap, 0, None).sum() / n:+.3f} points per moment")
