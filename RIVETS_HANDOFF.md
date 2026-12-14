# Rivets (1-2): handover

Everything learned about Donkey Kong's rivet board (level 1, board 2) from 2026-11-15 to 2026-11-21, written so someone new can pick it up without the conversation. The detailed day-by-day log is in PLAYBOOK.md ("Rivets, 1-2"); the measured facts are also in FINDINGS.md ("The rivet board, 1-2").

## The goal and Matt's rules

- **Goal:** clear 1-2 rivet boards as often as possible, as a **human** could. Matt (the user, a top DK player) wants it above 90%.
- **Human-limited:** it sees the game a few frames late (reaction time), presses land 0-1 frames late, it can't read the game's random numbers or know what the fireballs will do. It may know what a skilled player knows (how fireballs tend to behave, that the 2nd and 4th freeze, the difficulty rising with time).
- **No fireball jumps unless it's life or death.** (A limited planned version was tried: -25%.)
- **Clearing, not points:** no leeching off Kong.
- **Testing:** every test on the website (`tools/run_batch.py`, never raw runs without the live boards); **10,000 games per test**, on the same games as a reference with the same defaults; a fresh 10,000-game check before anything stays on; one run at a time on the machine; plain-language updates; commit only when asked.
- **Keep small gains** built on true knowledge of the game (Matt: "don't throw away a gain if it happens").
- **One expert player is called "player 3", never by name.**

## Where it stands

**~87.2%** of 1-2 boards cleared: `hp1` 8,722 / 10,000 on games 60000-69999 with the current defaults. Earlier headlines: 84.81% on 30,000 new games (`hd7`, before the last three gains). From 0% on 2026-11-15.

Reference runs with (nearly) current defaults: `hp1` (games 60000-69999, 8,722), `cvf` (70000-79999, 8,690, before the freezes and the hop plan).

Deaths now: about 2/3 after 2R (the right half), bunched right after the difficulty steps to 2 at 34 s (17-s bins: 18, 225, 534, 260, 113, 39, 125 for the timer).

## How the player works (`lua/rivets.lua`, ~1,550 lines; `native/rivsim.cpp`)

It's classic game AI, not machine learning. Each frame (`c.decide`):

1. **Sees** Mario and every fireball (all five slots) a few frames late; tracks each fireball's heading (smoothed velocity, 20-frame drift); which rivets are gone (0x6290 and position); the bonus timer (0x62B1).
2. **Picks the target:** the star order 2L, 4L, 5L, bottom hammer (LHAM), 3L, 3R, 2R, middle hammer (HAM, unless skipped), 4R, 5R; with Matt's crossing directions (2L left, 4L right, 5L left, 3L right, 3R right).
3. **Routes** to it: a shortest-path search over girder sections split by pulled rivets' gaps (the maze) and Kong; ladders cost 40; a gap jump costs 120 (`riv_gapjump_cost`).
4. **Lists options** (walk to the next step, climb on / back, wait, back off left / right, gap escapes, jumps for hammers, ...), each a short course over the next H = 36 frames.
5. **Scores them:** a worst-case check (could any fireball reach him, allowance REACH 4 px + speed x time, never across a gap, Kong and girder ends as walls); the whole-board safety map (time to spare where the move leaves him); the imagined futures (`rivsim`: 48 futures of every fireball by measured odds; share touched) as a tie-break.
6. **Big choices by the simulator:** the middle hammer or the rivets (playing both routes forward 240 frames; also through girder 3's middle; also hopping right from girder 2's middle); after 3R, down the right ladder or back over 3R's gap and down the middle; a two-step planner when waiting or every move is risky.
7. **Life-or-death jump** only with contact within 4 frames and a fireball at his girder's height.

### What's switched on (`lua/params.lua`, `riv_*`)

| Setting | What it does | Evidence |
|---|---|---|
| `riv_jump_hold` | every jump held 3 frames; a missed one is noticed | the 1-frame bug: 129 of 198 "in the air" deaths were him standing still |
| `riv_safe_w` 1 | the whole-board safety map in every choice (Matt: "think about the whole board") | +4.5% fresh |
| `riv_ladder_busy`, `riv_ladder_commit` 8 | never walk to a ladder a fireball is on; no hesitating on ladders (Matt) | +~1% |
| `riv_free_zone` 40, `riv_free_where` | free pass up the right (skip the middle hammer) when the right is clear and he's on the right (Matt; experts skip it 6/6 then) | +~1% |
| `riv_mc` 1, `riv_right` {reach=3} | imagined futures as a tie-break; tighter allowance after the left sweep | +1.2% |
| `riv_lod_dy` 4 | life-or-death jump only for a fireball at his girder's height (Matt) | +0.2% |
| `riv_plan2` 0.1 | two-step plans by the imagined futures when stuck or in danger | +0.5% fresh |
| `riv_choice_mc` 0.1, `riv_choice_via` "mid", `riv_choice_hop` | middle hammer or rivets by playing routes forward; also via girder 3's middle; also hop right from girder 2's middle (Matt) | +0.8%, +0.4%, +0.4% |
| `riv_down_mc` 0.15 | after 3R, down the right ladder or back over 3R's gap and down the middle | +1.5% fresh |
| `riv_freeze` 120, `riv_freeze_short` 16 | the 2nd / 4th fireballs' own freezes held still (Matt) | +0.2% |
| `riv_skip_ham` 100 | skip the middle hammer when nothing is up on the right (Matt) | early |

## Measured facts (his own games unless said)

- **Layout:** Mario's girder y 240, 200, 160, 120, 80 (girders 1-5). Rivet columns x 72-79 and 176-183 on girders 2-5. A rivet comes out at its middle; walking into a pulled gap is fatal; gaps can be jumped. Ladders up from girders 1-4: {24,120,224}, {32,88,160,216}, {40,120,208}, {48,80,168,200} (left x of 8-px columns).
- **Kong** stands on the top girder's middle: touching him kills (x 103-151 there); he splits that girder.
- **Timer** 0x62B1 (hundreds), ~137 frames a tick, runs out ~6,400 frames in. **Difficulty** 0x6380 steps every 2,040 frames (34 s).
- **Mario's jump** reaches only ~9 px; fireballs still touch him in the air. Jumps must be held 3 frames.
- **Fireballs:**
  - spawn every 256 frames while fewer than 5 are out, at a girder end (girders 1-4), on the side opposite Mario (line x 128);
  - never cross a pulled gap; walk through rivets still in;
  - a ladder going up taken on 16% of visits whatever Mario does; going down 22% only with Mario below, never otherwise;
  - turn ~12% per 8 frames on a girder; **turn towards Mario's side 66% (him level) / 74% (him below) / 52% (above)** — steerable;
  - speeds (with pauses) right 0.43 / 0.53 / 0.58, left 0.36 / 0.46 / 0.48 px/frame at difficulty 1 / 2 / 3; down ladders ~3x faster by difficulty 3; up ~0.20;
  - **freezes:** smashing one freezes the whole game a moment; apart from that **only the 2nd and 4th (slots 1, 3) stop on their own**: long ~336 frames at the top of a ladder going down, only from difficulty 3; shorter stops in steps of ~56 frames elsewhere.
- **The simulator** is calibrated (predicted share of a fireball reaching a spot within 90 frames vs real: error 0.005), but **over-predicts at Mario's own spot** (says 53%, real 27%): the fireballs react to where he really goes.
- **The experts** (barra and player 3's recordings, the WR video, a second world-class video in `videos/wc2/`): the star order; same left-side pace as ours; after 2R skip the middle hammer when the right is clear; with the middle hammer they leave 4R in and smash what comes through the 4R spot from girder 4 just left of it, moving to meet each one, pulling 4R as the hammer runs out; they wait in girder 3's middle (cut off at both ends) to time moves.

## Tried and didn't help (with numbers; 10,000 games unless said)

| Idea | Result | Why, where known |
|---|---|---|
| Hammer hunting | 826 vs 841 (1k) | |
| Leaving 2R for later; committing to moves; a dynamic order (early) | -7%, -13%, -8% | |
| Pull 2R and jump back | -1% | |
| Looking further ahead (worst case, or along headings) | -3% to -50% | he hesitates on ladders |
| Three-step planner | -0.4 to -0.7% | futures too uncertain that far |
| Hurry modes with the timer low (4 versions) | even | late timer games are stuck behind a fireball; risk swaps timer deaths for fireball deaths |
| Under-the-ladder rule (3 versions) | -0.4 to -4% | waiting at a ladder's foot is often his safest spot |
| Planned fireball jumps (limited) | -25% | the jump is only 9 px high |
| Free gap jumps in routes | -5% | a jump commits ~46 frames; fireballs reach him in the air |
| Gap jumps as planner steps; free pass from the middle; hop cost by landing | about even | |
| Spawn expectation in the simulator; the pull towards Mario in it | even; calibration worse | |
| Learnt danger table | -1 to -2% | "danger given how he then played it" doesn't transfer |
| General route choice (13 detours) | -8% | the best of many noisy estimates looks good by luck; detours cost time |
| Last-rivets "go round" choice | -5 to -6% | its detours need gap jumps, which the simulator underrates |
| Hammer farming at a fixed spot (5 versions) | best -0.5% | the experts move to meet each fireball |
| Waiting by Kong (Matt's points play), waiting at the left hammer | -2 to -5% | any waiting before the right half: more fireballs, harder right half |
| No hammer parking after 3R (option 1) | -3.5% | the parking does real work |
| Rivet order by the simulator (option 4) | -5% | the star order is right |
| Only smash on the right (option 5) | -0.5% | a smash now beats where its replacement appears |
| Simulator settings (touch distances, turn rate) | even or worse | already about right |
| Planner always on; longer horizon for big choices | not run (dropped) | |
| **Option 3: an all-knowing rivet search as a teacher** (`RSEARCH=1`, native `mac:rsearch`) | 23/64 vs the player's 55/64 at best | see below |

**The pattern:** changing the plan itself (order, waiting, smashing, detours) loses; the gains came from Matt's specific observations and from the simulator choosing between two ways to do the same next step at a known decision point.

### Option 3, the all-knowing search (unfinished)

`dkh.cpp`: `mac:rsearch(fn)` — request-then-answer (the main loop searches between frames; it must not run the game inside Lua's frame callback, which hung). Every 8 frames: every two-move sequence (stand, walk left / right, up, down, jump left / right / straight) on exact copies of the game, a 60-frame tail check, scored by rivets pulled and minus the route length to his target (`c.progress` in rivets.lua; the route's own cost leaves out the last walk across the rivet, so it's measured step by step). Hammers left to the normal player. Problems left: falls into gaps only kill on landing (after the search looked); counting "moving down off a ladder, not jumping" as death was too blunt (2/64: stepping off a ladder looks the same). A proper version needs an exact fall test (e.g. Mario's state byte for falling) and a better progress measure.

## How to test (and the traps)

```sh
python3 tools/run_batch.py NAME --level 1 --board 4 --games 10000 --first 60000 --native --note "…" --set key=value
```

- Compare game by game with a reference on the same games (saved / lost). About 25% of games change outcome with any change: ±30 in 10,000 is luck; a real 0.5% needs ~2 standard errors (sqrt(saved + lost)).
- Each run copies `lua/` when it starts (defaults in `runs/NAME/lua/params_base.lua`, or `params.lua` with no `--set`): later edits don't affect a running test, and a test's reference must have the same defaults.
- `--set` takes a Lua value: text needs quotes (`--set 'riv_choice_via="mid"'`).
- Check a run name is free first (`ls -d runs/NAME`): run_batch refuses a used one.
- Queue scripts: one plain list of runs; never wait with `pgrep -f "text"` that appears in the waiter's own command line.
- `--stall SECONDS` for slow players (the default kills a batch with no result for 120 s).
- Mark a batch you stop by hand as finished (`meta.json` "finished"), or the dashboard keeps showing it.
- Debugging: `RIVDBG=1` (or `all`) prints his state and reasons; `RIVOPTS=1` his options; `DOWNDBG`, `DIFFDBG`, `DEATHDBG=frame`, `FIRELOG=dir` (Mario and every fireball every 4 frames).

## Tools (rivets)

| Tool | What it does |
|---|---|
| `tools/rivet_review.py BATCH` | the computer's review of deaths: from 2 / 4 s before each, 11 choices x 2 trials (new dice) |
| `tools/rivet_review_states.py BATCH` | the board at the review's moments with a real answer |
| `tools/rivet_learn.py BATCH` | 1,500 ordinary right-half moments x 6 choices x 2 trials (option 2's data: `runs/frz3/learn/data.json`) |
| `tools/rivet_playout.py BATCH IDS` | every two-move sequence from every second of a death's last 12 |
| `tools/rivet_scen.py BATCH` | a setting tested on chosen moments (e.g. the deaths with the timer low) |
| `tools/death_video.py BATCH OUT --review FILE` | a review video for Matt (`REVIEW_BEFORE` frames of lead-in) |
| `tools/danger_rivets.py LOGRUN` | the learnt danger table (not used) |
| `native/rivsim.cpp` | the fireball simulator (`dkh_native.rivsim`) |

## Ideas not yet tried (or not properly)

- **A proper all-knowing search** (fix the fall test, better progress), then compare its choices with his in the same states: where they differ is where rules are.
- **Move-to-meet hammer use with the middle hammer** (the experts' farming, not a fixed spot): stay on girder 4 left of 4R, walk to meet each fireball coming through the 4R spot facing it, pull 4R as the hammer ends.
- **Steering fireballs** with the measured pull (they turn towards his side when he's level or below): positioning to draw them away from where he's going next. The simulator can't model the pull with a fixed course; it would need the course to react.
- **The safe room:** wait in girder 3's middle (cut off at both ends) to time the move up, as the experts do.
- **More replays per moment** for option 2 (2 trials per choice is mostly luck): ~10 trials per choice on fewer moments, to find patterns that hold.
- **A rivet-board version of the barrel player's danger table done causally** (from replays, not from logged play).
- Matt's review videos of current deaths have consistently been the best source of gains.

## 2026-11-21/22 (Fable): what a day of tests settled

- **Matt's ceiling: he dies on 1-2 about 0.01% of the time.** The whole 13% is the player's.
- **Where deaths are decided:** the escape measurement (`tools/rivet_escape.py`, 60 fireball deaths, new dice): his own play lives 19% from 0.5 s before, 50% from 1.5 s, 74% from 3 s, 91% from 6 s; a robust better move existed in 17 / 27 / 15 / 6 of 60. **Last 1.5 s, half dice; not position seconds earlier.** The robust escapes are ground moves (climb, walk to a ladder, down); 65% of his deaths are in the air (escape jumps over a gap 24%, fireball jumps 23%, route gap jumps 17%); route gap jumps 1.5 a game with 1.5% fatal, escape jumps 0.34 a game 5% fatal, fireball jumps 0.03 a game 33% fatal (`tools/jump_rates.py`).
- **Deaths move, they don't vanish:** making gap jumps wait when the landing is busy halved gap-jump deaths (193 -> 95) and raised escape-jump deaths by the same (251 -> 394). The hazard is being on a stretch a fireball is coming to (they turn towards Mario 66-74% of the time); which exit kills him is incidental.
- **The experts' strategy is the trap:** after the left sweep they run the right half with 1.5 fireballs to our 2.2, 2.25 trapped on the left to our 1.07, from 4.6 smashes a board to our 2.1 (respawns land on the left for both, 86-87%). By the end all five sit penned on the top-left while barra jumps for points beside Kong. **But at level 1 the smash count didn't move** with where he stands, what he chases, or keeping 3R in (hunt 2.41, hold 2.24, hold + hunt 2.42 vs 2.25); the experts' numbers come with more fireballs out (level 5+). The bottom hammer itself is worth a fifth of all clears (skipping it: -21 points).
- **The rivet pop (ROM 1A33):** a latch at Mario's x exactly 75 / 179, popped the next frame, in the air too; a fireball sitting on the rivet touches him at x 180, a pixel short. The timer can't kill him in the air (a jump delays a timer death ~41 frames). Timer deaths were 10% of deaths (5R left, dithering on the right ladders); the hurry traded them 3:1 for fireball deaths.
- **Rejected today (10,000 games unless stopped early):** last-rivet jump x3 (-46, -24 at 4,925, -7 of 3,000), hurry at 1000 (-73 at 6,767), hunt (+54, noise), hunt + ladder lure (-137 at 2,070), hold 3R (-73 at 2,729), hold 3R + hunt (+24), no bottom hammer (-419 at 2,010), bottom hammer only if busy (-25 at 2,123), gap cost 240 (-96 at 2,020), jumps by futures (+2), gap jump waits for the landing (+16).
- **Tools:** fast replay (`FAST_FORCE=600`, 1.5-3.5x, the same player on 200 takeovers), the early stop in `run_batch.py` (`--ref`, `runs/ref_L1_b4.txt`), progress lines for analysis runs, `rivet_smashes.py`, `rivet_pro_vs_us.py`, `jump_rates.py`, `decision_diff.py` (his option list at the moment a robust escape existed; the first case: the gap escape wasn't offered because it's only considered within 4 px of the take-off: `gr1` tests 40 px).
- **Reference runs with current defaults:** `hp1` (60000-69999, 8,722), `hp2` (70000-79999, 8,751).

## 2026-11-23 (Fable, day 3)

- **Standing: ~89.5%** (`sa2` 8,952 on 60000, `sa2f` 8,957 on 70000). Defaults added since day 1: `riv_gap_reach` 40 (+2 points), `riv_pullback` + far 160 + margin 30 (even, Matt wants it), `riv_smash_across` 40 + minx 80 (even, Matt wants it).
- **The decision diff (`tools/decision_diff.py`)** found the gap escape; four rounds since converged on ladder holds (closed, two forms) and re-routing (closed, two forms).
- **Smashes:** among games alive at 30 s, the clear rate by smashes made with the bottom hammer is 79 / 89 / 94 / 97 / 99% for 0 / 1 / 2 / 3 / 4; 36% of games smash nothing with it because nothing is on girder 3 at the grab. But no way of standing (`hb1`, `hb2`), chasing (`hn1`, `hn2`), timing the grab (`lax1`) or smashing across gaps (`sa1`, `sa2`) raised the smash count by more than ~0.3, and none raised the clear rate. The distribution at hammer time is luck at level 1.
- **Reflexes:** the last-second table from deaths only (jump away a second early) lost badly when applied: a reflex must be valued on ordinary moments, not deaths (`fjx1`). His fireball jumps survive ~20%.
- **Also closed:** difficulty-aware speeds in the worst-case check (`df2`), the frozen fireball at 5R (rare, waiting is right), look-ahead 30 / 42 (lost at 80%, not rerun).
- **Open:** the simulator's calibration for the big choices (Matt's #5): `"choices"` in the record, `tools/choice_check.py`; Matt's review of the ten most common death scenarios (`~/Desktop/rivet_deaths_review6.mp4`, `runs/sa2/review6.txt`).
- **Process lessons:** never `pgrep -f` a string that appears in another waiter's command line (7 idle hours on 11-23); run names collide with old barrel-board batches (`ej1`, `la1`): check `runs/NAME` first; a watchdog now alerts after 15 idle minutes.
- **Night of 11-23/24:** the hammer-or-rivets choice is a wash (his choices 90.3% from those moments, always-rivets 90.1%, always-hammer 89.0%; no board feature predicts the better option; `tools/choice_check.py`, `choice_features.py`). The danger-moment table (`tools/danger_table.py`, 300 ordinary danger moments, every move, new dice): his own play lives 97-100% at those moments and no single move beats it: **no reflex to learn; the deaths are the tail of moments he already plays as well as any move allows.** Grab timing for the bottom hammer (`lax1`) closed with numbers: more fireballs out at the grab means more smashes and a lower clear rate. `r5s1` (the 5R ladder by the top-girder fireball's side) +16, fresh check pending; a 30,000-game exam of the current defaults on 80000-109999 (`ex30`) for the headline.
- **11-24, day 4:** `ex30` 89.44% on 30,000 fresh games (before the fall fix). Matt's review of the ten most common death scenarios found 65 falls per 10,000 from the smash-across spot (3 px from the gap's edge; 5 px fixes it: `sx2` 9,009 on 60000, the first 90%+ set) and the turn-to-face rule (`riv_face` 80: 49 / 1 on 60000; fresh check `fc1f2` pending). Closed today: the hunt on the 89% player, the planner at every decision, the right-stretch way in the hammer choice, the gap escape at 60 px, the free hop right. **Rule for the future: after every adoption, count the deaths that are neither fireball nor timer (falls); the clear rate can hide a bug behind a gain.**
- **11-25, day 5: 90.27% on 30,000 fresh games (`ex30b`); `cur1` 9,062 on 60000 with falls at ~0 (edge guard).** Matt's review 7: "never jump into a fireball" (gating both the route's and the escape gap jumps on the landing, `jp4`) and the bold hammer grab (`gb1`) both lost; his prescribed moves for the other five classes, replayed on 50 deaths each (`tools/class_fix.py`), lose to his own play in four classes and win only as a deaths-only artifact in the fifth. **Method lesson: a reviewer's fix for one representative death must be checked on the whole class before building; four of five didn't hold.** The player's moment-to-moment play is now as good as any prescribed alternative on its common death classes; the remaining gains are structural or none.
- **11-25/26, day 6:** reviews 7 and 8 (20 death classes) drilled three ways: held sticks, destinations on the classes' deaths (`scenario_drill.py`), destinations on survivor-inclusive moments (`scenario_live.py` + `SCENLOG`). Three rules built from the deaths-only drill (`ru8t`, `ru4t`, `ru6t`) lost or tied where they fired; the two settings from review 8 (`hb13` no late hammer, `pk16` park near the ladder) lost; the live drill shows his play equal to the best alternative on the trigger moments. **Lesson, now firm: value any candidate on the moments the rule fires at, survivors included (`scenario_live.py`), before building; death-only evidence overstates every time.** Reviews still find mechanical bugs (falls, facing); they no longer find route rules that hold.
- **11-26, day 7: the value map.** State harvesting + replays from states built (`HARVEST=dir`, `X:name:frame`); 40,000 moments labelled in two stages; 0.9% weak; a model can't pick them precisely enough (13-15% vs 30% needed). Closed with numbers in FINDINGS.md. 1-2 stands at 90.3% (30,000 fresh), falls 0. Next direction is Matt's call: later rivet boards / unbuilt boards.
- **11-27/28, days 8-9: the live rollout, adopted (~91.9%).** `peek_live` in native/dkh.cpp (his own player plays each future on a machine copy with re-rolled dice; `ROLL_BEGIN/STEP/END` in agent.lua; `riv_roll*` in rivets.lua). roll8 9,145 vs 9,057; fresh roll8f 9,176 vs 9,046. Refs now roll8/roll8f; `dkh` is the rollout-capable binary. See FINDINGS "The live rollout" and PLAYBOOK "The 95% programme" (dials, then positioning).
- **11-29: a second machine.** Proxmox LXC `dkong-worker` (192.168.20.138, `ssh dkw`, 10 cores): same sources, `native/build_linux.sh`, deterministic with the Mac (200/200 games identical). `run_batch` uses it by default (`runs/remote.txt`), merging records and live boards. Memory: reference_dk_worker.
- **11-30: 1-2 closed at 91.4% (95% programme: everything around the rollout even). Later levels opened:** r2_-r5_ starts via `mkstart_level.lua`; the player at L5 clears 65.9% (fireballs 30%, timer 4%). The full-game goal (~97% per board at level 5) is now the rivet board at level 5, then the pie factory and elevators.

- **12-08 to 12-14: the learned player with search and its own death reviews.** rl61 alone 65.3% (hole guard, env.lua v18b: no falls), with the live search and whole moves 83.8% of 800. `tools/rl/death_fix.py` finds a fix for ~65% of the network's deaths, mostly 3-9 s before death; `fix_data.py` turns them into training data (rl76). Full write-up: FINDINGS.md, "The learned rivet player with search, and its own death reviews". Worker now on 192.168.20.50.
