# DK Humanistic AI

A program that plays Donkey Kong under human limits. It sees the game a few frames late, its presses land a frame late, it can't see the game's upcoming random numbers, and it plans ahead like a person. It plays the barrel boards 1-1 to 5-1 (from level 5 the barrel board stops getting harder, so 5-1 is the main barrel target: every barrel death gone, with fireball deaths counted separately), and since 2026-11-15 the rivet board 1-2.

It's game AI in the classic sense, not machine learning: every frame it looks (late, like a person), lists what it could do, scores each option (a worst-case check, a whole-board safety map, and a simulator that imagines dozens of futures of the fireballs from odds measured in its own games), and picks the best, with the expert's rules on top. It learns between games: measurements, large paired tests, and Matt's reviews.

- [PLAYBOOK.md](PLAYBOOK.md): every test in order, with its numbers and what was adopted. The working log.
- [FINDINGS.md](FINDINGS.md): what we've learned, including what didn't work, measured facts about the game, and lessons about testing.
- [RESULTS_LOG.md](RESULTS_LOG.md): every batch's result, added automatically.
- [HANDOFF.md](HANDOFF.md): the whole project in one place (every board, the rules, what worked and didn't), for picking it up fresh.
- [RIVETS_HANDOFF.md](RIVETS_HANDOFF.md): the rivet board in full.

## Where it stands (fresh 30,000-game exams, fireball deaths left out)

| Board | Cleared | Counting fireballs | Exam |
|---|---|---|---|
| 1-1 | 98.68% | | 2026-11-07 |
| 2-1 | 98.47% | 98.39% | `pe22`, 2026-11-12 |
| 3-1 | 95.49% | 94.98% | `pe30`, 2026-11-11; since then +0.7 on fresh 10,000-game checks |
| 4-1 | 95.45% | 94.76% | `pe42`, 2026-11-12; since then +0.1–0.2 on fresh checks |
| 5-1 | 98.69% | 97.21% | `pz40`, 2026-11-13 |
| **1-2 (rivets)** | **90.3%** (fireballs counted: rivet deaths are nearly all fireballs) | | `ex30b` 27,081 / 30,000 on fresh games 80000-109999 (the fast player; with the live rollout on, `hd30` 27,426 = 91.4% on the same games, but it makes tests 2.5x slower and is off since 11-30), 2026-11-25; the 10,000-game sets at 60000 / 70000 run 90.2-90.6%. Handover: [RIVETS_HANDOFF.md](RIVETS_HANDOFF.md) |
| rivets at levels 2 / 3 / 4 / 5 | 86.5% / 76.5% / 72.6% / 64.6% | | the fast player: 3,000 games each at levels 2-4 (`b2n`-`b4n`), 10,000 fresh games at level 5 (`ru10f`, 2026-12-02; the review-10 retreat rule is on at level 5 but the fresh check showed it even), 2026-11-30; starts made from the level-1 ones by re-initialising the board at that level; untuned for them yet |
| **level-5 rivets, the learned player** | **65.3%** alone on fresh boards (1,000 games, fireballs counted, no falls since the hole guard); **83.8%** with the live search (800 boards, 12-10; 86.5% on 200 with the hole guard, 12-13) | | `rl61` `ema_120` + `env.lua` v18b; a network trained by self-play at a 4-frame sight delay, a decision every 2 frames; the live search (`tools/rl/search_eval.py`) plays each candidate move out on copies of the game with new dice and switches when another clearly lives more often |

**All-knowing mode** (`SEARCH=1`, a separate record, not human-limited): it only presses inputs a copy of the game has played out and survived. 100% on every barrel board, fireballs included. See FINDINGS.md, "The all-knowing mode".

### The whole game, board by board (12-14)

| Level | Boards and clear rates |
|---|---|
| 1 | 1-1 barrels 98.7, 1-2 rivets 90.3 |
| 2 | 2-1 barrels 98.4, 2-2 elevators (not built), 2-3 rivets 86.5 (untuned) |
| 3 | 3-1 barrels ~95.7, 3-2 pies (not built), 3-3 elevators (not built), 3-4 rivets 76.5 (untuned) |
| 4 | 4-1 barrels ~94.9, 4-2 pies (not built), 4-3 barrels (untested, ~4-1), 4-4 elevators (not built), 4-5 rivets 72.6 (untuned) |
| 5 | 5-1 barrels 97.2, 5-2 pies (not built), 5-3 / 5-5 barrels (untested, ~5-1), 5-4 elevators (not built), 5-6 rivets 65.3 alone / ~84-86 with search |

Fireballs counted throughout. The pie and elevator boards have no player yet; a full game needs them.

## Running it

You need your own `dkong` ROM (not included). Batches run on the native runner: the dkx emulator with the compiled planner, about 5 times faster than MAME, and game for game the same. MAME 0.264 is used for the website's replays and for top players' recordings.

```sh
(cd native && make)                                                       # build native/build/dkh
python3 web/server.py                                                     # website on port 8765, live boards
python3 tools/run_batch.py my_test --level 5 --games 10000 --first 9000000 --native --note "…"   # a batch
python3 tools/compare.py ref my_test                                      # results, and saved / lost on the same games
```

`lua/agent.lua` holds the fixed human limits. `lua/policy.lua` (with `native/plan.cpp`, the compiled planner) holds the barrel rules, `lua/rivets.lua` (with `native/rivsim.cpp`, the fireball simulator) the rivet player, and `lua/params.lua` the settings, per level under `levels[N]` (rivet settings are `riv_*`). `--set key=value` overrides a setting for one batch (a Lua value: text needs quotes, `--set 'riv_choice_via="mid"'`).

Rivet batches: `python3 tools/run_batch.py NAME --level 1 --board 4 --games 10000 --first 60000 --native --note "…"` (starts `native/starts/r1_*`). Each run copies `lua/` when it starts (its defaults are in `runs/NAME/lua/params_base.lua` or `params.lua`), so later edits don't affect a running test.

## Tools

| Tool | What it does |
|---|---|
| `tools/autopsy.py` | traces deaths frame by frame and tries simple moves from save states (`TRACE_ONLY=1`: any game, trace only) |
| `tools/death_video.py` | a video of deaths, for review |
| `tools/grind_review.py` | tries a reviewer's fixes in each death's own game, at the moments where his own play still dies |
| `tools/review_rules.py`, `tools/setup_moves.py` | turns a fix into a narrow situation rule, finds every instance in fresh games and tries every move there |
| `tools/overnight_rules.py` | the whole review-to-rule cycle, unattended |
| `tools/rule_report.py` | what each rule did in the games where it acted: saved, lost |
| `tools/why_plan.py`, `tools/pred_vs_real.py`, `tools/collapse_check.py` | what the planner predicted, against what really happened |
| `tools/inp_check.py`, `tools/inp_trace.lua`, `tools/inp_study.py` | top players' MAME recordings: sync check, frame-by-frame trace, study |
| `tools/vid_extract.py`, `tools/vid_trace.py` | reads a video of a top player into the same trace format |
| `tools/expert_match.py`, `tools/steer_study.py` | compares his decisions and his barrel steering with the experts' |
| `tools/oracle_review.py` | the all-knowing mode on his deaths: when each was sealed, what killed him, and dice-proof human answers (new dice at the takeover) |
| `tools/oracle_why.py` | what his real planner made of each dice-proof answer, replaying the game exactly |
| `tools/tight_set.py` | 1,500 tight ordinary moments, each played on with new dice: a sensitive test for changes |
| `tools/pair_video.py` | a death, then the same game taken over by the all-knowing mode |
| `tools/rl/ppo.py` | the learned rivet player: trains a network by self-play on dkh copies (`lua/env.lua`, `tools/rl/dkenv.py`); `--eval` for its clear rate |
| `tools/rl/ceiling.py` | the yardstick for the learned player: the fast player's clear rate from the same harvested moments (`native/starts/m5h`), dice re-rolled |
| `tools/rl/widen.py` | carries a trained learned-player network over to more input features (zero weights for the new ones) |
| `tools/rl/collect.py` | imitation data: replays a batch's recorded games through `lua/env.lua`, saving what the learner would have seen and the fast player's press at every decision |
| `tools/rl/filter_data.py` | one curriculum stage of that data: decision frames with at most N rivets left, optionally only from cleared games |
| `tools/rl/clone.py` | behaviour cloning: fits the learned player's network to the fast player's presses; `ppo.py --resume` improves on it |
| `tools/rl/reset_head.py` | re-initialises the learned player's policy head (keeps body and value head): the way out of a head that no longer explores |
| `lua/env.lua` `HARVEST=subdir` | saves the states 1.5-5 s before the learner's own deaths as a moment set (`ppo.py --moments`); the training set follows the policy's weak spots |
| `ppo.py` `ema.pt` | the averaged weights of a run, the checkpoint to judge and carry forward: single saves swing 15-25 points on the same test |
| `tools/rl/search_eval.py` | the learned player with the live search: each decision, candidate moves (one press, or a press held 8 / 16 decisions) played out on copies with new dice; `--off` judges the network alone; `--harvest DIR` saves the states before each death; `--vidrec DIR` records the video RAM before each death |
| `tools/rl/death_fix.py` | the computer's own review of the learned player's deaths: from states 1-10 s before each, 32 alternatives (each press held for 8-64 decisions) on new dice; the earliest moment where one lives clearly more often is where the game was lost, and that is the fix |
| `tools/rl/fix_data.py` | turns those fixes into training decisions (state, press) for `ppo.py --expert/--bc` |
| `tools/rl/vid_render.py`, `tools/rl/review_video.py` | draw the board from saved video RAM with the arcade's graphics and MAME's palette (dkh has no screen); a grouped reel of deaths. `VIDREC_ALL=1 VIDREC_N=7200` records whole boards |
| `tools/danger_study.py` | a danger table learned from his own games |
| `tools/rivet_review.py` | rivets: the computer's own review of deaths: from 2 and 4 s before each, 11 choices, with new dice |
| `tools/rivet_review_states.py` | rivets: the board (fireballs and their headings) at the review's moments that have a real answer |
| `tools/rivet_playout.py` | rivets: plays a death out: every two-step move sequence from every second of the last 12 |
| `tools/rivet_scen.py` | rivets: a setting tested on chosen moments only (e.g. the deaths with the timer low) |
| `tools/danger_rivets.py` | rivets: the learnt danger table (tested, not used) |
| `tools/death_video.py --review FILE` | a review video of chosen deaths (`REVIEW_BEFORE` frames of lead-in) |
