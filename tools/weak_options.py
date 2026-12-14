#!/usr/bin/env python3
"""weak_options.py [--control 300]: what did he see at the weak moments? For every weak moment of the value map (an alternative 30+
points ahead at 10 dice; runs/hv2 + hv3 labels2.jsonl) and for CONTROL safe moments (his play lived every die), his own play is run
from the saved state to the moment and his whole option list printed there (OPTSAT): each option's first possible contact (frames;
nil = none within his look-ahead) and the share of imagined futures that touch him (mc), and his choice. If his own numbers already
flag the weak moments (the chosen option's mc high, every option hit soon), the lever is in how he weighs them; if the weak moments
look like the safe ones to him, his simulator can't see them either. Output: runs/weak_options.txt (+ the raw dumps .jsonl)."""
import argparse, collections, json, os, random, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ap = argparse.ArgumentParser(); ap.add_argument("--control", type=int, default=300)
a = ap.parse_args()
ALTS = ["left", "right", "up", "down", "jump left", "jump right"]
tmp = os.environ.get("CLAUDE_JOB_DIR", "/tmp") + "/tmp"
jobs = []
for batch, sdir in (("hv2", "m2"), ("hv3", "m3")):
    stats.use_starts(batch)
    games = {g["id"]: g for g in stats.load(batch, inputs=True)}
    rows = [json.loads(l) for l in open(f"{H}/runs/{batch}/labels2.jsonl")]
    weak = [r for r in rows if "acts" in r and max(r["acts"][k] for k in ALTS) - r["acts"]["own"] >= 0.3]
    safe = [r for r in rows if "acts" not in r]; random.Random(3).shuffle(safe)
    for grp, rs in (("weak", weak), ("safe", safe[:a.control // 2])):
        for r in rs:
            jobs.append((grp, batch, sdir, r, games[r["id"]]["inp"]))
def run(job):
    grp, batch, sdir, r, inp = job
    gid, f = r["id"], r["f"]; f0 = f - 24
    scen = f"{tmp}/wo_{gid}_{f}.txt"; open(scen, "w").write(f"{gid} {f} 0 {inp} X:{sdir}/{gid}_{f0}:{f0}\n")
    env = dict(os.environ, DKH=H, MODE="scenario", SCEN=scen, START_ID="0", STEP="1", LAST="0", OUT=f"{tmp}/wo_{gid}_{f}.jsonl", PARAMS=f"{H}/lua/params.lua",
               WORKER="0", LEVEL="1", START_PREFIX="r1_", NO_INPUTS="1", OPTSAT=str(f), STOP_AFTER="12", DICE="1",
               DKX_ROMS=os.path.expanduser("~/dkx-build/DK-x86-AI/dkx/roms"), DKH_STATES=f"{H}/native/starts")
    env.pop("FAST_FORCE", None)
    try: out = subprocess.run([f"{H}/native/build/dkh", f"{H}/lua/agent.lua"], env=env, capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired: return None
    lines = [l for l in out.stderr.splitlines() if l.startswith("OPTSAT")]
    for p in (scen, f"{tmp}/wo_{gid}_{f}.jsonl"):
        try: os.remove(p)
        except OSError: pass
    if not lines: return None
    l = lines[0]
    m = re.match(r"OPTSAT f=(\d+) x=(\d+) y=(\d+) lad=(\d+) target=(\S+) chose=(.*?) \| (.*)", l)
    if not m: return None
    opts = []
    for q in m.group(7).split("; "):
        mm = re.match(r"(.*) \[hit (\S+), mc (\S+)\]", q)
        if mm: opts.append({"name": mm.group(1), "hit": None if mm.group(2) == "nil" else int(mm.group(2)), "mc": None if mm.group(3) == "-" else float(mm.group(3))})
    rec = {"grp": grp, "batch": batch, "id": gid, "f": f, "x": int(m.group(2)), "y": int(m.group(3)), "target": m.group(5), "chose": m.group(6), "opts": opts, "own": r["acts"]["own"] if "acts" in r else r["own1"]}
    if "acts" in r: rec["best"] = max(ALTS, key=lambda k: r["acts"][k]); rec["best_p"] = r["acts"][rec["best"]]; rec["acts"] = r["acts"]
    return rec
print(f"{sum(j[0] == 'weak' for j in jobs)} weak and {sum(j[0] == 'safe' for j in jobs)} safe moments to look at", flush=True)
with ThreadPoolExecutor(8) as ex: recs = [r for r in ex.map(run, jobs) if r]
with open(f"{H}/runs/weak_options.jsonl", "w") as fo:
    for r in recs: fo.write(json.dumps(r) + "\n")
lines = [f"{len(recs)} moments read ({sum(r['grp'] == 'weak' for r in recs)} weak, {sum(r['grp'] == 'safe' for r in recs)} safe)"]
for grp in ("weak", "safe"):
    rs = [r for r in recs if r["grp"] == grp]
    if not rs: continue
    chosen = [next((o for o in r["opts"] if o["name"] == r["chose"]), None) for r in rs]
    mcs = [c["mc"] for c in chosen if c and c["mc"] is not None]; hits = [c["hit"] for c in chosen if c]
    nopts = [len(r["opts"]) for r in rs]; clean = [sum(1 for o in r["opts"] if o["hit"] is None) for r in rs]
    best_mc = [min((o["mc"] for o in r["opts"] if o["mc"] is not None), default=None) for r in rs]; best_mc = [b for b in best_mc if b is not None]
    lines.append(f"\n{grp} moments ({len(rs)}): his chosen option's imagined-futures contact share: mean {sum(mcs) / max(1, len(mcs)):.2f}, over 0.3 at {100 * sum(m > 0.3 for m in mcs) / max(1, len(mcs)):.0f}%; "
                 f"chosen option with a possible contact within his look-ahead: {100 * sum(h is not None for h in hits) / max(1, len(hits)):.0f}%; options {sum(nopts) / len(nopts):.1f} on average, of which contact-free {sum(clean) / len(clean):.1f}; "
                 f"the lowest contact share on offer: mean {sum(best_mc) / max(1, len(best_mc)):.2f}")
    lines.append("  what he chose: " + ", ".join(f"{k} {n}" for k, n in collections.Counter(r["chose"] for r in rs).most_common(8)))
    lines.append("  his targets: " + ", ".join(f"{k} {n}" for k, n in collections.Counter(r["target"] for r in rs).most_common(6)))
lines.append("\nweak moments, a sample (own -> the winning move; his choice and list):")
for r in [r for r in recs if r["grp"] == "weak"][:25]:
    lines.append(f"  game {r['id']} f {r['f']} x {r['x']} y {r['y']} target {r['target']}: own {100 * r['own']:.0f}% -> {r['best']} {100 * r['best_p']:.0f}%; chose '{r['chose']}' | " + "; ".join(f"{o['name']} [hit {o['hit']}, mc {o['mc']}]" for o in r["opts"]))
print("\n".join(lines)); open(f"{H}/runs/weak_options.txt", "w").write("\n".join(lines) + "\n")
