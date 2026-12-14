#!/usr/bin/env python3
"""expert_takeover.py [--name ex5] [--workers 8] [--limit N] (2026-12-04): OUR player from the EXPERTS' situations. For each moment in
runs/expert_states.txt (cut from the two experts' recordings at level 5+, every 300 frames of their rivet boards: id frame level
rivets-left lives score x y hammer), the recording is cut after that frame (tools/inp_cut.py) and MAME plays it back to there, then
our player takes over (lua/agent.lua TAKEOVER) and plays the board out. If he clears their situations like they do (~97%), their
edge is where they put themselves; if he dies like at home (his own moments clear 73.5%), it is how they move from moment to moment.
Records go to runs/NAME/games_<w>.jsonl (one game per MAME run); summary to runs/NAME/summary.txt."""
import argparse, collections, json, os, shutil, subprocess, sys, threading, queue, time
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats
ap = argparse.ArgumentParser(); ap.add_argument("--name", default="ex5"); ap.add_argument("--workers", type=int, default=8); ap.add_argument("--limit", type=int, default=0); ap.add_argument("--only", help="comma-separated ids")
a = ap.parse_args()
INPS = {0: f"{H}/inps/barra 1178400.inp", 500: f"{H}/inps/player3 2026-02-09.inp"}
moments = []
for l in open(f"{H}/runs/expert_states.txt"):
    w = l.split()
    if len(w) >= 9: moments.append(dict(id=int(w[0]), f=int(w[1]), level=int(w[2]), left=int(w[3]), lives=int(w[4]), x=int(w[6]), y=int(w[7]), ham=int(w[8])))
if a.only: keep = set(int(x) for x in a.only.split(",")); moments = [m for m in moments if m["id"] in keep]
if a.limit: moments = moments[:a.limit]
d = f"{H}/runs/{a.name}"; os.makedirs(f"{d}/cut", exist_ok=True)
stats.ensure_ram(); GRID = stats.grid_dir(); shutil.rmtree(GRID, ignore_errors=True); os.makedirs(GRID, exist_ok=True)   # the live boards (Matt: every test visible)
json.dump({"name": a.name, "games": len(moments), "workers": a.workers, "note": "our player taking over the experts' level-5+ rivet boards at their moments (MAME playback of their recordings, cut)", "level": 5, "board": 4, "native": False, "started": time.time()}, open(f"{d}/meta.json", "w"))
q = queue.Queue()
for m in moments: q.put(m)
def work(w):
    while True:
        try: m = q.get_nowait()
        except queue.Empty: return
        inp = INPS[0] if m["id"] < 500 else INPS[500]
        cut = f"{d}/cut/{m['id']}.inp"
        if not os.path.exists(cut): subprocess.run([sys.executable, f"{H}/tools/inp_cut.py", inp, str(m["f"]), cut], check=True, stdout=subprocess.DEVNULL)
        env = dict(os.environ, DKH=H, MODE="batch", START_ID=str(m["id"]), STEP="1", LAST=str(m["id"]), OUT=f"{d}/games_{w}.jsonl", PARAMS=f"{H}/lua/params.lua", WORKER=str(w), LEVEL="5", TAKEOVER=str(m["f"] + 1), NO_INPUTS="1", GRID=GRID)
        cmd = [f"{H}/tools/mame.sh", "-input_directory", f"{d}/cut", "-playback", f"{m['id']}.inp", "-nothrottle", "-numprocessors", "1", "-samplerate", "1000", "-autoboot_script", f"{H}/lua/agent.lua"]
        try: subprocess.run(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2400)
        except subprocess.TimeoutExpired: print(f"moment {m['id']} timed out", flush=True)
        os.remove(cut)
        print(f"moment {m['id']} (frame {m['f']}, level {m['level']}, {m['left']} left) done", flush=True)
ts = [threading.Thread(target=work, args=(w,)) for w in range(a.workers)]
for t in ts: t.start()
for t in ts: t.join()
# summary
recs = {}
for w in range(a.workers):
    p = f"{d}/games_{w}.jsonl"
    if os.path.exists(p):
        for l in open(p):
            try: r = json.loads(l); recs[r["id"]] = r
            except Exception: pass
M = {m["id"]: m for m in moments}
lines = [f"{len(recs)} of {len(moments)} expert moments played out by our player (MAME, their recordings cut at the moment)"]
c = lambda r: r["outcome"] == "clear"
lines.append(f"cleared {sum(c(r) for r in recs.values())} ({100 * sum(c(r) for r in recs.values()) / max(1, len(recs)):.1f}%); outcomes {dict(collections.Counter(r['outcome'] for r in recs.values()))}")
lines.append("(his own moments, every 120 frames of his own level-5 games, cleared 73.5% to the end of the board: runs/strategy_oracle.txt)")
for key, lab in (("left", "rivets left at the takeover"), ("level", "level")):
    lines.append(f"by {lab}:")
    for v in sorted({M[i][key] for i in recs}):
        sub = [recs[i] for i in recs if M[i][key] == v]
        lines.append(f"  {v:3d}: {100 * sum(c(r) for r in sub) / len(sub):5.1f}%  n={len(sub)}")
print("\n".join(lines)); open(f"{d}/summary.txt", "w").write("\n".join(lines) + "\n")
