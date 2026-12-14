#!/usr/bin/env python3
"""Plays a batch of games across the workers: run_batch.py NAME [--games N] [--workers W]"""
import argparse, glob, json, os, shutil, subprocess, sys, time

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STALL_SECONDS = 120
sys.path.insert(0, f"{H}/tools")
import stats


def log_result(a, s, stalled):
    """One line per batch in RESULTS_LOG.md, with the rule changes it tested, so nothing gets lost."""
    path = f"{H}/RESULTS_LOG.md"
    if not os.path.exists(path):
        open(path, "w").write("# Test results\n\nAdded automatically after each batch. Conclusions are in FINDINGS.md.\n\n"
                              "| Date | Batch | What was tested | Rule changes | First game | Games | Cleared | At least (95%) | Hit 9,500+ | Median score |\n"
                              "|---|---|---|---|---|---|---|---|---|---|\n")
    note = (a.note or "") + (" (STALLED)" if stalled else "")
    with open(path, "a") as f:
        f.write(f"| {time.strftime('%Y-%m-%d %H:%M')} | {a.name} | {note} | {', '.join(a.set)} | {a.first} | {s['games']:,} | "
                f"{s['clear_rate']:.1%} ({s['clear_rate_all']:.1%} with fireballs) | {s['clear_rate_low']:.1%} | {s['goal_rate']:.1%} | {s['score_median']:,} |\n")


def say(text):
    subprocess.run([sys.executable, f"{H}/tools/say.py", text])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--games", type=int, default=1000)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--note", default="")
    ap.add_argument("--first", type=int, default=0, help="first game number, for testing on a fresh set of games")
    ap.add_argument("--board", type=int, default=1, help="4: start on the level's rivet board (starts r<level>_)")
    ap.add_argument("--stall", type=int, default=0, help="seconds without a result before the batch counts as stuck (default 120; slow players, e.g. RSEARCH, need more)")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="override a rule for this batch only (Lua value)")
    ap.add_argument("--level", type=int, default=1, help="level whose first barrel board to play (needs make_starts.py --level N)")
    ap.add_argument("--no-inputs", action="store_true", help="don't save each game's inputs (uses far less disk, but those games can't be replayed)")
    ap.add_argument("--no-grid", action="store_true", help="don't publish positions for the website")
    ap.add_argument("--remote", nargs="*", default=[], help="HOST:N: also run N workers on that machine over ssh (2026-11-29, the Proxmox worker): the same player, records merged")
    ap.add_argument("--ids", help="a file of game ids, one per line: play exactly these (index 0..N-1 replaces first/games)")
    ap.add_argument("--prefix", help="start states to play from (default by level/board: s, lN_, rN_); e.g. e5_ for states cut from an expert's recording (2026-12-04)")
    ap.add_argument("--native", action="store_true", help="play on dkx (native/build/dkh) instead of MAME: the same games, input for input, about 5x faster")
    ap.add_argument("--ref", help="the batch to compare with game by game; a losing test is stopped early (default: runs/ref_L<level>_b<board>.txt; 'none' for no early stop)")
    a = ap.parse_args()
    ref_file = f"{H}/runs/ref_L{a.level}_b{a.board}.txt"
    if not a.ref and os.path.exists(ref_file):
        a.ref = open(ref_file).read().strip()
    if a.ref == "none" or (a.ref and not os.path.isdir(f"{H}/runs/{a.ref}")):
        a.ref = None
    d = f"{H}/runs/{a.name}"
    if os.path.exists(d):
        sys.exit(f"{d} already exists")
    os.makedirs(d)
    # keep the exact rules each batch played under
    shutil.copytree(f"{H}/lua", f"{d}/lua")
    if a.set:
        os.rename(f"{d}/lua/params.lua", f"{d}/lua/params_base.lua")
        lines = [f'local p = dofile("{d}/lua/params_base.lua")'] + [f"for _, l in pairs(p.levels or {{}}) do l.{kv.split('=', 1)[0]} = nil end\np.{kv.split('=', 1)[0]} = {kv.split('=', 1)[1]}" for kv in a.set] + ["return p"]   # a setting for this batch beats the level's own
        open(f"{d}/lua/params.lua", "w").write("\n".join(lines) + "\n")
    if a.ids:
        a.first, a.games = 0, sum(1 for l in open(a.ids) if l.strip())
    json.dump({"name": a.name, "games": a.games, "workers": a.workers + sum(int(r.split(":")[1]) for r in a.remote if ":" in r), "note": a.note, "level": a.level, "board": a.board, "native": a.native, "started": time.time()}, open(f"{d}/meta.json", "w"))
    stats.ensure_ram()
    GRID = stats.grid_dir()
    shutil.rmtree(GRID, ignore_errors=True)
    os.makedirs(GRID, exist_ok=True)
    say(f"Testing: {a.note or a.name} ({a.games:,} games). Waiting for results")
    procs = []
    # the default remote workers (2026-11-29): runs/remote.txt lists "host:N" lines; each host is used if it answers (a dead host is
    # skipped with a note, the run goes on here alone); --remote none keeps a run local
    if a.remote == ["none"]:
        a.remote = []
    elif not a.remote and os.path.exists(f"{H}/runs/remote.txt"):
        for line in open(f"{H}/runs/remote.txt"):
            r = line.split("#")[0].strip()
            if not r: continue
            host = r.split(":")[0]
            ok = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6", host, f"test -x dkong-human/native/build/dkh"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
            if ok: a.remote.append(r)
            else: print(f"remote worker {host} not answering or not built: running here alone")
    remotes = [(r.split(":")[0], int(r.split(":")[1])) for r in a.remote]
    # each machine takes a contiguous block of the games in proportion to its speed ("host:N:share", share of all games; default:
    # equal per core), so neither sits idle at the end (dH: the Mac's 8 finished while the worker's 10 had 300 games left)
    shares = {}
    for r in a.remote:
        f = r.split(":")
        if len(f) > 2: shares[f[0]] = float(f[2])
    total_cores = a.workers + sum(n for _, n in remotes)
    for h, n in remotes: shares.setdefault(h, n / total_cores)
    if remotes: print("remote workers: " + ", ".join(f"{h} x{n} ({100 * shares[h]:.0f}% of the games)" for h, n in remotes))
    total = a.workers + sum(n for _, n in remotes)
    n_local = a.games - sum(int(round(a.games * shares[h])) for h, _ in remotes) if remotes else a.games
    for w in range(a.workers):
        env = dict(os.environ, DKH=H, MODE="batch", START_ID=str(a.first + w), STEP=str(a.workers), LAST=str(a.first + n_local - 1), OUT=f"{d}/games_{w}.jsonl",
                   PARAMS=f"{d}/lua/params.lua", WORKER=str(w), LEVEL=str(a.level), START_PREFIX=a.prefix or (f"r{a.level}_" if a.board == 4 else "s" if a.level == 1 else f"l{a.level}_"))
        if a.ids:
            env["IDS"] = os.path.abspath(a.ids)
        if a.no_inputs:
            env["NO_INPUTS"] = "1"
        if not a.no_grid:
            env["GRID"] = GRID
        if a.native:
            env.update(DKX_ROMS=os.path.expanduser("~/dkx-build/DK-x86-AI/dkx/roms"), DKH_STATES=f"{H}/native/starts")
            cmd = [os.environ.get("DKH_BIN", f"{H}/native/build/dkh"), f"{H}/lua/agent.lua"]
        else:
            cmd = [f"{H}/tools/mame.sh", "-nothrottle", "-numprocessors", "1", "-samplerate", "1000", "-state_directory", f"{H}/starts",
                   "-autoboot_script", f"{H}/lua/agent.lua"]
        procs.append(subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    # remote workers (--remote HOST:N): the code and this run's params go over first; each worker writes games_r<w>.jsonl there and
    # touches done_r<w> when it exits; the files are pulled back every 30 s (so progress, the early stop and the live totals see them)
    RH = "dkong-human"   # the repo's path on the worker, relative to its home
    rdir = f"{RH}/runs/{a.name}"
    w0 = a.workers
    for host, n in remotes:
        subprocess.run(["rsync", "-az", "--exclude", "__pycache__", f"{H}/lua/", f"{host}:{RH}/lua/"], check=True)
        subprocess.run(["ssh", host, f"mkdir -p {rdir}/lua"], check=True)
        # this run's params (and the base they dofile) with the Mac's absolute paths rewritten to the worker's home
        rhome = subprocess.run(["ssh", host, "echo $HOME"], capture_output=True, text=True, check=True).stdout.strip()
        rtmp = f"{d}/lua/remote"; os.makedirs(rtmp, exist_ok=True)
        for fn in os.listdir(f"{d}/lua"):
            if fn.endswith(".lua"):
                open(f"{rtmp}/{fn}", "w").write(open(f"{d}/lua/{fn}").read().replace(H, f"{rhome}/{RH}"))
        subprocess.run(["rsync", "-az", f"{rtmp}/", f"{host}:{rdir}/lua/"], check=True)
        ids_env = ""
        if a.ids:
            subprocess.run(["rsync", "-az", os.path.abspath(a.ids), f"{host}:{rdir}/ids.txt"], check=True)
            ids_env = f"IDS=$HOME/{rdir}/ids.txt "
        prefix = a.prefix or (("r%d_" % a.level) if a.board == 4 else ("s" if a.level == 1 else "l%d_" % a.level))
        # the live boards (Matt: every test visible): remote workers publish to a grid dir there, pulled into the local one every 2 s
        grid_env = "" if a.no_grid else f"GRID=$HOME/{rdir}/grid "
        if not a.no_grid: subprocess.run(["ssh", host, f"mkdir -p {rdir}/grid"], check=True)
        launch = []
        blk = int(round(a.games * shares[host])); b0 = a.first + n_local + sum(int(round(a.games * shares[h2])) for h2, _ in remotes if h2 < host)
        for k in range(n):
            w = w0 + k
            launch.append(f"(DKH=$HOME/{RH} MODE=batch START_ID={b0 + k} STEP={n} LAST={b0 + blk - 1} OUT=$HOME/{rdir}/games_r{w}.jsonl PARAMS=$HOME/{rdir}/lua/params.lua WORKER={w} LEVEL={a.level} START_PREFIX={prefix} {'NO_INPUTS=1 ' if a.no_inputs else ''}{ids_env}{grid_env}DKX_ROMS=$HOME/dkx-build/DK-x86-AI/dkx/roms DKH_STATES=$HOME/{RH}/native/starts nohup $HOME/{RH}/native/build/dkh $HOME/{RH}/lua/agent.lua >/dev/null 2>&1; touch $HOME/{rdir}/done_r{w}) >/dev/null 2>&1 &")
        subprocess.run(["ssh", host, " ".join(launch)], check=True)   # (each entry ends in "&": no separator)
        w0 += n
    def pull_remote():
        for host, n in remotes:
            subprocess.run(["rsync", "-az", "--include", "games_r*.jsonl", "--include", "done_r*", "--exclude", "*", f"{host}:{rdir}/", f"{d}/"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    def pull_grid():
        if a.no_grid: return
        for host, n in remotes:
            subprocess.run(["rsync", "-az", "--include", "*.json", "--exclude", "*", f"{host}:{rdir}/grid/", f"{GRID}/"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    last_grid = time.time()
    def remote_alive():
        return any(not os.path.exists(f"{d}/done_r{w}") for w in range(a.workers, total))
    def kill_remote():
        for host, n in remotes:
            subprocess.run(["ssh", host, "pkill -x dkh; true"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    last_pull = time.time()
    t0 = time.time()
    stalled = False
    early = None
    ref_games = {g["id"]: g["outcome"] for g in stats.load(a.ref)} if a.ref else None
    last_size, last_change, last_check = -1, time.time(), time.time()
    while any(p.poll() is None for p in procs) or (remotes and remote_alive()):
        time.sleep(1)
        if remotes and time.time() - last_pull > 30:
            last_pull = time.time(); pull_remote()
        if remotes and time.time() - last_grid > 2:
            last_grid = time.time(); pull_grid()
        # results should keep arriving; if they stop, the batch is stuck, so say so instead of sitting silently
        size = sum(os.path.getsize(f) for f in glob.glob(f"{d}/games_*.jsonl"))
        if size != last_size:
            last_size, last_change = size, time.time()
        elif time.time() - last_change > (a.stall or STALL_SECONDS):
            stalled = True
            for p in procs:
                p.kill()
            kill_remote()
            break
        # the early stop (Matt, 2026-11-21: a result that's clear at 3,000 games needn't run to 10,000): every minute from 2,000
        # games on, saved and lost against the reference on the same games; three noise widths down (sqrt of the games that
        # changed outcome), with at least 30 changed, and it can't recover: stop it
        if ref_games and time.time() - last_check > 60:
            last_check = time.time()
            done = {g["id"]: g["outcome"] for g in stats.load(a.name)}
            if len(done) >= 2000:
                saved = sum(1 for i, o in done.items() if o == "clear" and ref_games.get(i) not in (None, "clear"))
                lost = sum(1 for i, o in done.items() if o != "clear" and ref_games.get(i) == "clear")
                if saved + lost >= 30 and saved - lost < -3 * (saved + lost) ** 0.5:
                    early = f"stopped early at {len(done):,} games: losing, saved {saved} / lost {lost} against {a.ref}"
                    for p in procs:
                        p.kill()
                    kill_remote()
                    break
    if remotes:
        time.sleep(2); pull_remote()
    el = time.time() - t0
    if stalled:
        say(f"Problem: {a.note or a.name} stopped producing results and was stopped")
        print(f"{a.name}: STALLED, no results for {STALL_SECONDS}s")
    if early:
        say(f"Result: {a.note or a.name}: {early}")
        print(f"{a.name}: {early}")
    games = stats.load(a.name)
    meta = json.load(open(f"{d}/meta.json"))
    meta.update(seconds=el, finished=time.time())
    if early:
        meta["stopped_early"] = early
        meta["note"] = (meta.get("note") or "") + f" ({early})"
        a.note = meta["note"]
    json.dump(meta, open(f"{d}/meta.json", "w"))
    s = stats.summary(games)
    stats.totals()              # count it now, in case the batch gets deleted later
    say(f"Result: {a.note or a.name} survived {s['clear_rate']:.1%} of {s['games']:,} games, not counting {s['fireball_deaths']} fireball deaths")
    log_result(a, s, stalled)
    print(f"{a.name}: {s['games']} games in {el:.0f}s ({s['games'] / max(el, 1):.1f}/s)")
    print(f"clear {s['clear_rate']:.1%} without fireball deaths ({s['fireball_deaths']}), {s['clear_rate_all']:.1%} with; goal {s['goal_rate']:.1%}; median clear score {s['score_median']}, best {s['score_max']}; distinct games {s['variety']}")
    # (2026-11-24: a fall count next to the clear rate; 65 falls per 10,000 hid behind a gain for two days)
    falls = sum(1 for g in games if g["outcome"] not in ("clear", "timeout") and g.get("cause") != "fireball" and g["frames"] < 6000)
    print(f"falls (neither fireball nor timer): {falls}")
    say(f"{a.name}: {falls} falls in {s['games']:,} games" + (" (watch this: the usual is about 10 per 10,000)" if falls > 2 * max(1, s['games']) // 1000 else ""))
    print("reached floor:", s["floors"])
    for k, v in s["causes"]:
        print(f"  {v:5d}  {k}")


if __name__ == "__main__":
    main()
