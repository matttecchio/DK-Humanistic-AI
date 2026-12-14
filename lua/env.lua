-- env.lua (2026-12-05, Matt: "find a way to complete the entire game"): the rivet board as a learning environment on dkh.
-- A trainer (tools/rl/dkenv.py) drives it over stdin/stdout. Every K frames it gets what a human sees of the board, delayed
-- DELAY frames (the same sight delay as agent.lua), and answers with one of 8 presses, held for the next K frames. No RNG is read.
-- Lines in:  "r STATE" (a new game from the saved state STATE, e.g. r5_017 or m5h/60000_1200; the dice (0x6018/9) are re-rolled
--            so no start's luck can be learnt) and "a ACT" (0 none, 1 left, 2 right, 3 up, 4 down, 5 jump, 6 jump left, 7 jump right).
-- Lines out: "o DONE REWARD OUTCOME F1 F2 ..." after every decision frame (DONE 1 ends the game: OUTCOME clear/fire/fall/timeout; fire = a fireball touching him, as agent.lua judges it).
-- Reward (v5, 2026-12-05): +1 a rivet, +1 each girder reached for the first time, +0.02 a pixel of new height, +8 a clear; a death
-- (the timer too) ends the game and earns nothing. ENV_DEATH (a penalty, default 0) and ENV_STEP_COST (default 0) exist for
-- experiments: a death penalty with discounting rewards hiding (dying later is cheaper), and a step cost rewards dying early.
-- (v11, 2026-12-06) the rule player's advice: lua/rivets.lua (the fast player, rules only: no rollout, no strategic layer) plays
-- alongside, seeing the same delayed board, and the 8-way press it would make now is 8 one-hot features before the mask. The
-- learner can start by ignoring it (tools/rl/widen.py pads a trained network) and learn when to follow it and when not to; the
-- rule player is human-limited (no RNG read), so a learner that sees its advice still is. LEVEL (default 5) picks its parameters.
-- (v12, 2026-12-06) Kong on the top girder is a wall for the mask and the girder-end features (see ends_of).
-- (v13, 2026-12-07) HARVEST=subdir saves the states 1.5-5 s before this policy's deaths as a moment set (see HARVEST below).
-- (v16, 2026-12-08) an "h 0" command at a decision also harvests (the search's trap moments; harvest_back).
-- (v17, 2026-12-11) OBSERVE=file: under MAME -playback of an expert's recording, no commands are read; on every rivet board from
-- level OBS_MINLEVEL (5) on, the features are computed exactly as in play and written with the 8-way press the expert made over
-- the next K frames ("d LEVEL ACT FEATURES"), "b ID LEVEL" at a board's start and "e ID OUTCOME" at its end: their own presses as
-- training data (tools/rl/expert_data.py). Rebuilding their boards on dkh drifts within a second (the random number), so it is MAME.
-- "m MASK" (debug / replay checks): the raw press MASK (left 1, right 2, up 4, down 8, jump 16) for the next K frames.
-- "r STATE PRESSES" (imitation data, tools/rl/collect.py): plays a recorded game's presses (one char a frame, 48 + mask, as
-- agent.lua records them) to its end, writing "d REWARD ACT FEATURES" at every decision frame (ACT = the 8-way press those 4
-- frames were closest to) and the usual "o 1 ..." line when it ends. Env: START_PREFIX (r5_), NSTARTS (64), ENV_K (4),
-- ENV_DELAY (8), GRID / WORKER (the website, as agent.lua publishes it).
local mac = manager.machine
local sp, F = nil, {}
local NAMES = {"P1 Left", "P1 Right", "P1 Up", "P1 Down", "P1 Button 1"}
local K = tonumber(os.getenv("ENV_K") or 4)
local DELAY = tonumber(os.getenv("ENV_DELAY") or 8)
local JUMP_HOLD = 2
local STEP_COST = tonumber(os.getenv("ENV_STEP_COST") or 0)
local DEATH = tonumber(os.getenv("ENV_DEATH") or 0)
local GRID, WORKER = os.getenv("GRID"), os.getenv("WORKER") or "e0"
local GRID_EVERY = tonumber(os.getenv("GRID_EVERY") or 0.016)
local MAXF = 11000
-- (v14, 2026-12-07) ENV_DANGER=1: 15 danger features before the advice (see features)
local DANGER = os.getenv("ENV_DANGER") == "1"
-- (v15, 2026-12-07) decision-time search (tools/rl/search_eval.py). SRCH_SAVE=subdir: a copy saves its machine state at every
-- decision into a ring of 40 (subdir/WORKER_slot, slot = decision number % 40), so a searcher can restart from what he saw DELAY
-- frames ago. "r STATE PMASKS" starts a game from STATE with these raw masks (one char a frame, 48 + mask) played first and no
-- decision asked until they run out: the presses already made since that frame, then the press being tried. "r" is also taken
-- mid-game (the copy drops its game), so a rollout can be cut off at its horizon.
local SRCH_SAVE = os.getenv("SRCH_SAVE")
-- (12-07) HARVEST=subdir: the learner's own pre-death moments. Every HARVEST_EVERY frames of a game the machine state is saved
-- into a ring of 8 slots (t_WORKER_slot.sta); when the game ends in a death the slots from 90 to 300 frames before it are copied to
-- WORKER_game_frame.sta (the frame counted from the board's start, as in m5h names) and listed in moments_WORKER.txt ("game frame
-- name", agent.lua's harvest format) and info_WORKER.txt ("name rivets_left x y level"), so a training set of the states where
-- this policy loses can be built (tools/rl/ppo.py --moments). The subdir must exist under DKH_STATES.
local HARVEST = os.getenv("HARVEST")
-- (2026-12-13) VIDREC=dir: the last VIDREC_N frames (12 s) of video and sprite RAM (0x7000-0x77FF, with the sprite bank, palette bank
-- and flip) before each fire / fall death go to dir/WORKER_GAME.vid, for review clips drawn by tools/rl/vid_render.py (dkh has no
-- screen of its own). Header line: "vid WORKER GAME OUTCOME LEVEL RIVETS_LEFT GIRDER HAMMER X Y FRAMES", then 2051 bytes a frame.
local VIDREC, VID_N = os.getenv("VIDREC"), tonumber(os.getenv("VIDREC_N") or 720)
-- (2026-12-14) VIDREC_ALL=1: every game is written, clears and timeouts too (a whole board to watch, with VIDREC_N large)
local VID_ALL = os.getenv("VIDREC_ALL") == "1"
local vring, vgame = {}, 0
local HARV_EVERY = tonumber(os.getenv("HARVEST_EVERY") or 60)
-- (2026-12-13) how far back before a death the saved slots become moments (frames; 90-300 as before by default). With
-- HARVEST_EVERY 75, HARV_MIN 60 and HARV_MAX 600 the eight slots cover 1-10 s back: the death analysis (tools/rl/death_fix.py)
-- searches from each for the earliest plan that lives.
local HARV_MIN, HARV_MAX = tonumber(os.getenv("HARV_MIN") or 90), tonumber(os.getenv("HARV_MAX") or 300)
local STATES = os.getenv("DKH_STATES")
local HARVF, INFOF
if HARVEST then
  HARVF = io.open(string.format("%s/%s/moments_%s.txt", STATES, HARVEST, WORKER), "a")
  INFOF = io.open(string.format("%s/%s/info_%s.txt", STATES, HARVEST, WORKER), "a")
end
local function copy_file(src, dst)
  local fi = io.open(src, "rb"); if not fi then return false end
  local data = fi:read("a"); fi:close()
  local fo = io.open(dst, "wb"); if not fo then return false end
  fo:write(data); fo:close(); return true
end
local ACTS = {[0] = 0, 1, 2, 4, 8, 16, 17, 18}
local function r(a) return sp:readv_u8(a) end
local function bcd(v) return (v >> 4) * 10 + (v & 15) end
local function score() return bcd(r(0x60B4)) * 10000 + bcd(r(0x60B3)) * 100 + bcd(r(0x60B2)) end
local function apply(m) for i = 1, 5 do F[i]:set_value((m >> (i - 1)) & 1) end end
local FY = {240, 200, 160, 120, 80}
local function floor_of(y) local best, bi = 1e9, 1; for i, fy in ipairs(FY) do if math.abs(y - fy) < best then best, bi = math.abs(y - fy), i end end; return bi end

local g            -- the game: f (frames), ring (observations by frame), mask, lives0, rivets, played
local played, cleared, last_out, gid = 0, 0, "", 0
local grid_t = 0

local function rivets()
  local rv = {}
  for _, row in ipairs({26, 21, 16, 11}) do for _, col in ipairs({9, 22}) do rv[#rv + 1] = (r(0x7400 + (31 - col) * 32 + row) == 0xb7) and 1 or 0 end end
  return rv
end
local HOME = os.getenv("DKH") or "."
local RIV = dofile(HOME .. "/lua/rivets.lua")
local params = dofile(HOME .. "/lua/params.lua")
for k, v in pairs(params.levels and params.levels[tonumber(os.getenv("LEVEL") or 5)] or {}) do params[k] = v end
params.riv_roll = false; params.riv_strat = false
-- the 8-way press closest to a raw press mask (left 1, right 2, up 4, down 8, jump 16): a jump wins, then the first direction set
local function act_of(m)
  if type(m) ~= "number" then return 0 end
  if m & 16 ~= 0 then return (m & 1 ~= 0) and 6 or (m & 2 ~= 0) and 7 or 5 end
  return (m & 1 ~= 0) and 1 or (m & 2 ~= 0) and 2 or (m & 4 ~= 0) and 3 or (m & 8 ~= 0) and 4 or 0
end
local function observe()
  local o = {x = r(0x6203), y = r(0x6205), lad = r(0x6215), jmp = r(0x6216), ham = r(0x6217), t = r(0x62B1), oil = r(0x6348),
    face = (r(0x6207) >= 0x80) and 1 or 0, hleft = (2 - r(0x6395)) * 256 - r(0x6394),
    ham_mid = (r(0x6690) == 1 and r(0x6691) == 0) and 1 or 0, ham_left = (r(0x6680) == 1 and r(0x6681) == 0) and 1 or 0,
    rv = rivets(), f = {}}
  for k = 0, 4 do
    local a = 0x6400 + 0x20 * k
    if r(a) & 1 == 1 then o.f[k] = {x = r(a + 3), y = r(a + 5)} end
  end
  -- the same frame as agent.lua's observe() builds it, for the rule player (its fireballs are a list; its face is 1 / -1)
  o.a = {x = o.x, y = o.y, lad = o.lad, jmp = o.jmp, ham = o.ham, kong = r(0x690D), t = o.t, oil = o.oil, fc = r(0x601A), hamtop = o.ham_left,
    face = (r(0x6207) >= 0x80) and 1 or -1, hcnt = r(0x6394), hleft = o.hleft, board = r(0x6227), rivets_left = r(0x6290), level = r(0x6229),
    ham_mid = o.ham_mid, ham_left = o.ham_left, b = {}, f = {}}
  for k = 0, 4 do if o.f[k] then o.a.f[#o.a.f + 1] = {k = k, x = o.f[k].x, y = o.f[k].y} end end
  return o
end

local function publish(o)
  local now = os.clock()
  if now - grid_t < GRID_EVERY then return end
  grid_t = now
  local fs = {}
  for k = 0, 4 do if o.f[k] then fs[#fs + 1] = "[" .. o.f[k].x .. "," .. o.f[k].y .. "]" end end
  local h = io.open(GRID .. "/" .. WORKER .. ".tmp", "w")
  if not h then return end
  local hm = ""
  for _, a in ipairs({0x6680, 0x6690}) do
    if r(a) == 1 and r(a + 1) == 1 then hm = string.format("%d,%d,%d", r(a + 3), r(a + 5), (r(a + 5) >= o.y - 2) and 1 or 0) end
  end
  local it = {0, 0, 0, o.ham_left, o.ham_mid}
  h:write(string.format('{"w":"%s","id":%d,"frame":%d,"score":%d,"timer":%d,"level":%d,"floor":%d,"x":%d,"y":%d,"ham":%d,"played":%d,"cleared":%d,"last":"%s","board":%d,"rv":[%s],"it":[%s],"hm":[%s],"b":[],"f":[%s]}',
    WORKER, gid, g.f, score(), o.t * 100, r(0x6229), floor_of(o.y), o.x, o.y, o.ham, played, cleared, last_out, r(0x6227), table.concat(o.rv, ","), table.concat(it, ","), hm, table.concat(fs, ",")))
  h:close(); os.rename(GRID .. "/" .. WORKER .. ".tmp", GRID .. "/" .. WORKER .. ".json")
end

-- the board a human knows by heart (rivets.lua's measurements): ladders up from each girder, girder ends, rivets, hammers
local LADDERS = {{24, 120, 224}, {32, 88, 160, 216}, {40, 120, 208}, {48, 80, 168, 200}}
local ENDS = {{19, 234}, {27, 229}, {28, 221}, {43, 213}, {51, 205}}
local RIVX = {72, 176}
-- (v12, 2026-12-06) Kong stands on the top girder's middle (rivets.lua: touching him kills from x ~103 / ~151), so for a player
-- on that girder the walkable span ends at him: the side he is on runs from the girder's end to Kong. rl33's "falls" on girder 5
-- (10% of its 5-6-rivet games) were jumps and steps into Kong.
local KONG_L, KONG_R = 102, 152
local function ends_of(fl, x)
  if fl < 5 then return ENDS[fl] end
  if x < 128 then return {ENDS[5][1], KONG_L} end
  return {KONG_R, ENDS[5][2]}
end
local function near_ladders(list, x)
  -- the nearest ladder centre at or left of x and at or right of x, as signed distances / 128 (1 = none that side), and whether
  -- he is in a ladder's grab window (x from the ladder's x to x + 7, as rivets.lua has it: up or down works right now)
  local l, rr, here = -1, 1, 0
  if list then for _, lx in ipairs(list) do
    local d = (lx + 4 - x) / 128; if d <= 0 and d > l then l = d end; if d >= 0 and d < rr then rr = d end
    if x >= lx and x <= lx + 7 then here = 1 end
  end end
  return l, rr, here
end
-- (v9, 2026-12-05) a route planner's advice, as a player plans one: the shortest way over the girders and ladders to any rivet
-- still in, ignoring the fireballs (dodging is the network's job). Nodes: his spot, every ladder end, every rivet still in;
-- walking costs a px a px plus 24 for each pulled rivet's gap crossed (a jump), a ladder 80. Features: the next waypoint
-- (dx / 128, girders up), the whole way / 512, and the rivet it leads to (dx / 128, girders up); all 0 with no rivet left.
local function route(o, fl, t)
  local nodes, id = {}, {}
  local function node(f_, x_, lad) local k = f_ * 1000 + x_; if not id[k] then nodes[#nodes + 1] = {fl = f_, x = x_}; id[k] = #nodes end; if lad then nodes[id[k]].lad = true end; return id[k] end
  local src = node(fl, o.x)
  for f_ = 1, 4 do for _, lx in ipairs(LADDERS[f_]) do node(f_, lx + 4, true); node(f_ + 1, lx + 4, true) end end
  local goals = {}
  for i = 1, 8 do if o.rv[i] == 1 then goals[node(2 + (i - 1) // 2, RIVX[(i - 1) % 2 + 1] + 4)] = true end end
  if next(goals) == nil then for _ = 1, 5 do t[#t + 1] = 0 end; return end
  local function walk(a, b)
    if a.fl ~= b.fl then return nil end
    local c, lo, hi = math.abs(a.x - b.x), math.min(a.x, b.x), math.max(a.x, b.x)
    for i = 1, 8 do
      if o.rv[i] == 0 and 2 + (i - 1) // 2 == a.fl then
        local cx = RIVX[(i - 1) % 2 + 1] + 4
        if cx > lo and cx < hi then c = c + 24 end
      end
    end
    return c
  end
  local dist, prev, done = {}, {}, {}
  for i = 1, #nodes do dist[i] = 1e9 end
  dist[src] = 0
  for _ = 1, #nodes do
    local u, best = nil, 1e9
    for i = 1, #nodes do if not done[i] and dist[i] < best then u, best = i, dist[i] end end
    if not u then break end
    done[u] = true
    if goals[u] then
      local path = {u}
      while prev[path[#path]] do path[#path + 1] = prev[path[#path]] end
      local nxt = u
      for i = #path - 1, 1, -1 do nxt = path[i]; if nodes[nxt].fl ~= fl or math.abs(nodes[nxt].x - o.x) >= 3 then break end end
      t[#t + 1] = (nodes[nxt].x - o.x) / 128; t[#t + 1] = (nodes[nxt].fl - fl) / 4; t[#t + 1] = best / 512
      t[#t + 1] = (nodes[u].x - o.x) / 128; t[#t + 1] = (nodes[u].fl - fl) / 4
      return
    end
    for v = 1, #nodes do
      if not done[v] then
        local c = walk(nodes[u], nodes[v])
        if not c and nodes[u].lad and nodes[v].lad and math.abs(nodes[u].fl - nodes[v].fl) == 1 and nodes[u].x == nodes[v].x then c = 80 end
        if c and dist[u] + c < dist[v] then dist[v] = dist[u] + c; prev[v] = u end
      end
    end
  end
  for _ = 1, 5 do t[#t + 1] = 0 end
end
local function geometry(o, t)
  local fl = floor_of(o.y)
  local ul, ur, uh = near_ladders(LADDERS[fl], o.x)
  local dl, dr, dh = near_ladders(LADDERS[fl - 1], o.x)
  t[#t + 1] = fl / 5
  t[#t + 1] = ul; t[#t + 1] = ur; t[#t + 1] = uh
  t[#t + 1] = dl; t[#t + 1] = dr; t[#t + 1] = dh
  t.uh, t.dh = uh, dh
  local ee = ends_of(fl, o.x)
  t[#t + 1] = (o.x - ee[1]) / 128; t[#t + 1] = (ee[2] - o.x) / 128
  -- the nearest rivet still in (rv order: rows 26, 21, 16, 11 = girders 2, 3, 4, 5; cols 9, 22 = x 72, 176): dx, dy; and how many on his girder
  local best, bdx, bdy, here = 1e9, 0, 0, 0
  for i = 1, 8 do
    if o.rv[i] == 1 then
      local g_, x_ = 2 + (i - 1) // 2, RIVX[(i - 1) % 2 + 1] + 4
      local dx, dy = (x_ - o.x) / 128, (g_ - fl) / 4
      if g_ == fl then here = here + 1 end
      local d = math.abs(dx) + 4 * math.abs(dy)
      if d < best then best, bdx, bdy = d, dx, dy end
    end
  end
  t[#t + 1] = bdx; t[#t + 1] = bdy; t[#t + 1] = here / 2
  -- the holes the pulled rivets left on his girder: the nearest at or left of him and at or right of him (signed / 128, 1 = none)
  local hl, hr = -1, 1
  for i = 1, 8 do
    if o.rv[i] == 0 and 2 + (i - 1) // 2 == fl then
      local d = (RIVX[(i - 1) % 2 + 1] + 4 - o.x) / 128
      if d <= 0 and d > hl then hl = d end
      if d >= 0 and d < hr then hr = d end
    end
  end
  t[#t + 1] = hl; t[#t + 1] = hr
  -- the hammers on their stands: the middle one (girder 4, x 124) and the left one (girder 3, x 30), relative
  t[#t + 1] = o.ham_mid == 1 and (124 - o.x) / 128 or 0; t[#t + 1] = o.ham_mid == 1 and (4 - fl) / 4 or 0
  t[#t + 1] = o.ham_left == 1 and (30 - o.x) / 128 or 0; t[#t + 1] = o.ham_left == 1 and (3 - fl) / 4 or 0
  route(o, fl, t)
end
-- the features: what he sees DELAY frames ago, with each fireball's movement over the last K frames before that
local function features(f)
  local fs = math.max(1, f - DELAY)
  local o, p = g.ring[fs], g.ring[math.max(1, fs - K)]
  local t = {o.x / 256, o.y / 256, (o.lad ~= 0) and 1 or 0, (o.jmp ~= 0) and 1 or 0, o.face, (o.ham ~= 0) and 1 or 0, (o.ham ~= 0) and o.hleft / 512 or 0,
    o.ham_mid, o.ham_left, o.t / 80, o.oil, (f + g.fo) / MAXF}
  for i = 1, 8 do t[#t + 1] = o.rv[i] end
  geometry(o, t)
  -- the fireballs nearest first (the same one keeps its slot between the two frames compared)
  local order = {}
  for k = 0, 4 do if o.f[k] then order[#order + 1] = k end end
  table.sort(order, function(a, b) local fa, fb = o.f[a], o.f[b]; return math.abs(fa.x - o.x) + math.abs(fa.y - o.y) < math.abs(fb.x - o.x) + math.abs(fb.y - o.y) end)
  for i = 1, 5 do
    local k = order[i]
    local fb = k and o.f[k]
    if fb then
      local pb = p.f[k]
      t[#t + 1] = 1; t[#t + 1] = fb.x / 256; t[#t + 1] = fb.y / 256
      t[#t + 1] = pb and (fb.x - pb.x) / K or 0; t[#t + 1] = pb and (fb.y - pb.y) / K or 0
      t[#t + 1] = (fb.x - o.x) / 128; t[#t + 1] = (fb.y - o.y) / 128
      -- where it was 8 and 16 frames earlier, relative to where he is now: its recent path (v7)
      for _, back in ipairs({8, 16}) do
        local q = g.ring[math.max(1, fs - back)]; local qb = q and q.f[k]
        t[#t + 1] = qb and (qb.x - o.x) / 128 or (fb.x - o.x) / 128; t[#t + 1] = qb and (qb.y - o.y) / 128 or (fb.y - o.y) / 128
      end
    else
      for _ = 1, 11 do t[#t + 1] = 0 end
    end
  end
  -- (v14) danger, as the rules' clear_at judges it: for spots 24 and 12 px left, here, 12 and 24 px right on his present girder,
  -- 8, 16 and 32 frames from now, 1 when a fireball he saw (DELAY frames ago, carried on at the speed it had then) could be
  -- there: within 12 px in height and 8 px plus a quarter px a frame along. The network had to work this out from positions.
  if DANGER then
    local n = g.ring[f] or o
    local my = FY[floor_of(n.y)]
    for _, tt in ipairs({8, 16, 32}) do
      local T = (f - fs) + tt
      for _, dx in ipairs({-24, -12, 0, 12, 24}) do
        local hit = 0
        for k = 0, 4 do
          local fb, pb = o.f[k], p.f[k]
          if fb then
            local vx, vy = pb and (fb.x - pb.x) / K or 0, pb and (fb.y - pb.y) / K or 0
            local fx, fy = fb.x + vx * T, fb.y + vy * T
            if math.abs(fy - my) < 12 and math.abs(fx - (n.x + dx)) < 8 + 0.25 * T then hit = 1 end
          end
        end
        t[#t + 1] = hit
      end
    end
  end
  -- (v11) what the rule player would press now, from the same delayed frame (its "now" is his real spot, as in agent.lua), one-hot
  local hint = 0
  if g.adv then
    local now = g.ring[f] or o
    o.a.now = {x = now.x, y = now.y, lad = now.lad, jmp = now.jmp, fc = now.a.fc, face = now.a.face}
    hint = act_of(g.adv.decide(o.a, g.adv_f0 + f, f - fs))
  end
  if g.adv then for i = 0, 7 do t[#t + 1] = (i == hint) and 1 or 0 end end
  -- which presses do anything right now (how the controls work, which a player knows): in the air none; on a ladder up / down;
  -- on a girder left / right, up or down only in a ladder's grab window, jumps only without the hammer. The last 8 features.
  local mk = {1, 0, 0, 0, 0, 0, 0, 0}
  if o.jmp ~= 0 then
  elseif o.lad ~= 0 then mk[4] = 1; mk[5] = 1
  else
    mk[2] = 1; mk[3] = 1
    if t.uh == 1 then mk[4] = 1 end
    if t.dh == 1 then mk[5] = 1 end
    if o.ham == 0 then mk[6] = 1; mk[7] = 1; mk[8] = 1 end
    -- (2026-12-05, v8) a player never walks off the edge of a pulled rivet's gap on his girder, nor jumps into one (rl16's network
    -- fell in 2.9% of its one-rivet games): within K+3 px of a gap's middle the plain step towards it is off, and a jump (21 px)
    -- landing within 4 px of the middle is off. His own position is the present one: he knows what he pressed.
    -- (v10) the margin is K+6: with K+3 he still toppled in from a step that ended at the edge (sampled play fell 18 times in
    -- 1000 two-rivet games, 10 of them with the hammer); and the girders' ends the same way (he jumped off girder 3's right end).
    local n = g.ring[f] or o
    local nfl = floor_of(n.y)
    for i = 1, 8 do
      if n.rv[i] == 0 and 2 + (i - 1) // 2 == nfl then
        local d = n.x - (RIVX[(i - 1) % 2 + 1] + 4)
        if d > 0 and d <= K + 6 then mk[2] = 0 end
        if d < 0 and -d <= K + 6 then mk[3] = 0 end
        if math.abs(d - 21) < 6 then mk[7] = 0 end
        if math.abs(d + 21) < 6 then mk[8] = 0 end
      end
      -- (2026-12-13, v18) a rivet still in pops as Mario passes x 75 / 179 (in the air too), so a jump in place on it lands in
      -- the hole it opens, and a jump across that lands where the hole will be does the same: off (Matt: "he shouldn't fall").
      -- The experts' waiting jumps taught the expert-trained nets (rl70-73) to jump in place on rivets: 3-10% of boards fell.
      if n.rv[i] == 1 and 2 + (i - 1) // 2 == nfl then
        local d = n.x - (RIVX[(i - 1) % 2 + 1] + 4)
        if math.abs(d + 1) <= K + 2 then mk[6] = 0 end
        if math.abs(d - 21) < 6 then mk[7] = 0 end
        if math.abs(d + 21) < 6 then mk[8] = 0 end
      end
    end
    -- (v12) a girder's end (or Kong) is an edge, so the step margin is the gap's edge margin, K+2 px: K+6 from an end kept him
    -- from the left ladders of girders 4 and 5 (x 40 and 48, grab windows to 47 and 55, girder ends 43 and 51), so the top-left
    -- corner was a trap he could only wait in; the advice followed with the mask on cleared 9% of five-rivet moments, 54.6 without.
    local e = ends_of(nfl, n.x)
    if n.x - e[1] <= K + 2 then mk[2] = 0 end
    if e[2] - n.x <= K + 2 then mk[3] = 0 end
    if n.x - 21 < e[1] + 4 then mk[7] = 0 end
    if n.x + 21 > e[2] - 4 then mk[8] = 0 end
  end
  -- (v12) the mask is the network's safety net, not the rule player's: the press the advice makes is always allowed (the rules
  -- know the board's edges and ladders to the pixel; 45% of the advice on five-rivet moments fell foul of the margins, ladders
  -- beside girder ends above all, and a player that could not take the advised step waited there for the timer).
  if g.adv and mk[hint + 1] == 0 then mk[hint + 1] = 1 end
  -- (2026-12-13, v18b) holes, over the advice too (Matt: "he shouldn't fall"; rl61 fell on 2.2% of fresh boards, the
  -- expert-trained nets 3-10%). Walking through a rivet still in (x 71-80 / 175-184), the only press is to carry straight on, as
  -- the rule player has done since 11-15 (rivets.lua "across the gap"): stopping, turning or jumping there drops him into the hole
  -- it leaves. The hole is the column where it popped (x 75 / 179, one px left of v8's middle: from x 76 / 180 he could step into
  -- it): within K+6 px no step towards it and no jump landing in it, whatever the advice says. Jumps towards it stay: the jump
  -- across a pulled rivet is the main escape (blocking them: 45.8% vs 64.2% on 400), though one pressed just after landing doesn't
  -- take off and walks him in (2 falls in 400).
  local n, p3 = g.ring[f] or o, g.ring[f - 3]
  local nfl = floor_of(n.y)
  if n.jmp == 0 and n.lad == 0 and nfl >= 2 then
    local dx = p3 and (n.x - p3.x) or 0
    for i = 1, 8 do
      if 2 + (i - 1) // 2 == nfl then
        local d = n.x - (RIVX[(i - 1) % 2 + 1] + 4)
        if n.rv[i] == 1 and dx ~= 0 and d >= -5 and d <= 4 then
          local keep = dx < 0 and 2 or 3
          for j = 1, 8 do mk[j] = (j == keep) and 1 or 0 end
        elseif n.rv[i] == 0 then
          local h = d + 1
          if h > 0 and h <= K + 6 then mk[2] = 0 end
          if h < 0 and -h <= K + 6 then mk[3] = 0 end
          if math.abs(h - 21) < 6 then mk[7] = 0 end
          if math.abs(h + 21) < 6 then mk[8] = 0 end
        end
      end
    end
  end
  for i = 1, 8 do t[#t + 1] = mk[i] end
  for i, v in ipairs(t) do t[i] = string.format("%.4f", v) end
  return table.concat(t, " "), mk
end

-- the 8-way press closest to a recorded 4-frame window: a jump in it wins (held 2 frames here), then the commonest direction
local function replay_act(f)
  local jump, dir, cnt = false, 0, {}
  for i = f, f + K - 1 do
    local b = g.replay:byte(i); local m = b and b - 48 or 0
    if m & 16 ~= 0 then jump = true; if m & 1 ~= 0 then dir = 1 elseif m & 2 ~= 0 then dir = 2 end end
    local d = (m & 1 ~= 0) and 1 or (m & 2 ~= 0) and 2 or (m & 4 ~= 0) and 3 or (m & 8 ~= 0) and 4 or 0
    cnt[d] = (cnt[d] or 0) + 1
  end
  if jump then return dir == 1 and 6 or dir == 2 and 7 or 5 end
  local best, bc = 0, -1
  for d, c in pairs(cnt) do if c > bc or (c == bc and d > best) then best, bc = d, c end end
  return best
end
local function new_game(start, presses)
  mac:load(start)
  g = {f = 0, ring = {}, mask = 0, jump_for = 0, acc = 0, loading = true, start = start, replay = presses, hslot = {}, hdone = {}}
  -- (v15) "P" presses may end ":F:A": the copy's frame count and the rule advisor's start frame carry on from the searched
  -- game's (F frames into it, the advisor's A), so the network's time feature, the timer cut-off and the advisor's difficulty
  -- estimate are the real game's and not a new board's
  g.fo = 0
  if presses and presses:sub(1, 1) == "P" then
    -- and ":R": the dice are kept on loading and re-rolled R frames in (where he last saw the board), so the frames before
    -- replay the real game and the rule advisor, fed every decision of them, rebuilds its memory of the fireballs
    local m, fo, ao, ro = presses:match("^P([^:]*):?(%d*):?(%d*):?(%d*)$")
    g.pre = m; g.replay = nil; g.fo = tonumber(fo) or 0; g.pre_ao = tonumber(ao); g.reroll_at = tonumber(ro)
    apply(g.pre:byte(1) - 48)
  end
  gid = gid + 1
  if not os.getenv("ENV_NO_HINT") then
    g.adv = RIV.new(params); g.adv.game_id = gid
    g.adv_f0 = g.pre_ao or tonumber(start:match("_(%d+)$")) or 0
  end
end
local function read_cmd()
  local line = io.read("l")
  if not line then mac:exit(); return nil end
  local c, v, rest = line:match("^(%a) (%S+) ?(%S*)")
  return c, c == "r" and v or tonumber(v), rest ~= "" and rest or nil
end
math.randomseed(os.time() + (tonumber((WORKER:gsub("%D", ""))) or 0) * 7919)

-- (v16, 12-08) the HARVEST slots from 90 to 300 frames back become moments; called on a death and on an "h" command (the
-- decision-time search sends it when every press it tried lived on few dice: a trap, whether or not the game then dies). A slot
-- is written once per game.
local function harvest_back()
  for slot, h in pairs(g.hslot) do
    local back = g.f - h.f
    if back >= HARV_MIN and back <= HARV_MAX and not g.hdone[h.f] then
      g.hdone[h.f] = true
      local name = string.format("%s/%s_%d_%d", HARVEST, WORKER, gid, (g.adv_f0 or 0) + h.f)
      if copy_file(string.format("%s/%s/t_%s_%d.sta", STATES, HARVEST, WORKER, slot), STATES .. "/" .. name .. ".sta") then
        HARVF:write(string.format("%d %d %s\n", gid, h.f, name)); INFOF:write(string.format("%s %d %d %d 5\n", name, h.left, h.x, h.y)); HARVF:flush(); INFOF:flush()
      end
    end
  end
end
local OBS = os.getenv("OBSERVE")
local OBSF, obs = nil, {on = false, pm = nil, id = 0}
local OBS_MIN = tonumber(os.getenv("OBS_MINLEVEL") or 5)
local function obs_frame()
  if not sp then
    local c = mac.devices[":maincpu"]; if not c then return end
    sp = c.spaces["program"]; obs.in0 = mac.ioport.ports[":IN0"]; OBSF = io.open(OBS, "a")
  end
  local m = r(0x600A)
  if obs.on and m ~= 0x0C then
    obs.on = false
    OBSF:write(string.format("e %d %s\n", obs.id, m == 0x16 and "clear" or "lost")); OBSF:flush()
  end
  if not obs.on and m == 0x0C and obs.pm ~= 0x0C and r(0x6227) == 4 and r(0x6229) >= OBS_MIN then
    obs.on = true; obs.id = obs.id + 1; gid = gid + 1; obs.q = {}
    g = {f = 0, ring = {}, mask = 0, jump_for = 0, acc = 0, fo = 0, hslot = {}, hdone = {}, inb = {}}
    g.adv = RIV.new(params); g.adv.game_id = gid; g.adv_f0 = 0
    local rv = rivets()
    for i = 1, 8 do if rv[i] == 0 then g.adv.gone[(2 + (i - 1) // 2) .. ((i - 1) % 2 == 0 and "L" or "R")] = true end end
    if not (r(0x6690) == 1 and r(0x6691) == 0) then g.adv.ham_tried.HAM = true end
    if not (r(0x6680) == 1 and r(0x6681) == 0) then g.adv.ham_tried.LHAM = true end
    g.adv.f0 = 5
    OBSF:write(string.format("b %d %d\n", obs.id, r(0x6229)))
  end
  obs.pm = m
  if not obs.on then return end
  g.f = g.f + 1
  local o = observe()
  g.ring[g.f] = o; g.ring[g.f - DELAY - K - 20] = nil
  -- IN0 read now is what was held during this frame (right 1, left 2 there; left 1, right 2 in a press mask)
  local b = obs.in0:read() & 0xFF
  g.inb[g.f] = ((b & 1) << 1) | ((b & 2) >> 1) | (b & 0x1C)
  if g.f % K == 0 then
    -- (v17b) the press after the decision 2K frames ago, labelled once K more frames show whether a jump really began: the
    -- experts hold the button through the air, so a jump counts only where it is pressed with Mario on the ground the frame before
    -- (not on a ladder) and his jump flag (0x6216, set the frame the press is read) comes on within K + 2 frames; direction = stick then
    local pd = obs.q[1]
    if pd and pd.f <= g.f - 2 * K then
      table.remove(obs.q, 1)
      local jump, dir, cnt = false, 0, {}
      for i = pd.f + 1, pd.f + K do
        local mm = g.inb[i] or 0
        local oi = g.ring[i - 1]
        if not jump and mm & 16 ~= 0 and oi and oi.jmp == 0 and oi.lad == 0 then
          for j = i, math.min(i + K + 2, g.f) do
            if g.ring[j] and g.ring[j].jmp ~= 0 then jump = true; break end
          end
          if jump then dir = (mm & 1 ~= 0) and 1 or (mm & 2 ~= 0) and 2 or 0 end
        end
        local d = (mm & 1 ~= 0) and 1 or (mm & 2 ~= 0) and 2 or (mm & 4 ~= 0) and 3 or (mm & 8 ~= 0) and 4 or 0
        cnt[d] = (cnt[d] or 0) + 1
      end
      local act
      if jump then act = dir == 1 and 6 or dir == 2 and 7 or 5
      else local best, bc = 0, -1; for d, c in pairs(cnt) do if c > bc or (c == bc and d > best) then best, bc = d, c end end; act = best end
      if pd.mk[act + 1] == 0 then act = 0 end
      OBSF:write(string.format("d %d %d %s\n", pd.lv, act, pd.fs))
    end
    local fs, mk = features(g.f)
    obs.q[#obs.q + 1] = {f = g.f, fs = fs, mk = mk, lv = r(0x6229)}
  end
  g.inb[g.f - 4 * K] = nil
end

emu.register_frame_done(function()
  if OBS then obs_frame(); return end
  if not sp then
    sp = mac.devices[":maincpu"].spaces["program"]
    for i, n in ipairs(NAMES) do F[i] = mac.ioport.ports[":IN0"].fields[n] end
    local c, v, rest = read_cmd()
    if c ~= "r" then mac:exit(); return end
    new_game(v, rest); return
  end
  if g.loading then
    g.loading = nil; g.lives0 = r(0x6228); g.rivets_left = r(0x6290); g.top = floor_of(r(0x6205)); g.hmax = 240 - r(0x6205)
    if not os.getenv("ENV_KEEP_DICE") and not g.reroll_at then sp:write_u8(0x6018, math.random(0, 255)); sp:write_u8(0x6019, math.random(0, 255)) end
    if g.adv then
      local rv = rivets()
      for i = 1, 8 do if rv[i] == 0 then g.adv.gone[(2 + (i - 1) // 2) .. ((i - 1) % 2 == 0 and "L" or "R")] = true end end
      if not (r(0x6690) == 1 and r(0x6691) == 0) then g.adv.ham_tried.HAM = true end
      if not (r(0x6680) == 1 and r(0x6681) == 0) then g.adv.ham_tried.LHAM = true end
      g.adv.f0 = 5
    end
  end
  g.f = g.f + 1
  local mode = r(0x600A)
  local o = observe()
  g.ring[g.f] = o; g.ring[g.f - DELAY - K - 20] = nil
  if GRID then publish(o) end
  if VIDREC and not g.loading then
    local sb, pb, fl = sp:video_regs()
    vring[g.f] = string.char(sb, pb, fl) .. sp:read_range(0x7000, 0x800); vring[g.f - VID_N] = nil
  end
  -- (v16) one frame after a decision frame: dkh keeps one pending save a frame, and SRCH_SAVE saves at every decision
  if HARVEST and not g.loading and g.f % HARV_EVERY == 1 then
    local slot = math.floor(g.f / HARV_EVERY) % 8
    g.hslot[slot] = {f = g.f, left = r(0x6290), x = o.x, y = o.y}
    mac:save(string.format("%s/t_%s_%d", HARVEST, WORKER, slot))
  end
  local gone = mode ~= 0x0C or r(0x6200) == 0 or r(0x639D) ~= 0 or r(0x6228) < g.lives0
  local out
  if mode == 0x16 then out = "clear"
  elseif gone then
    out = (o.t == 0 or o.t >= 240) and "timeout" or "fall"
    if out == "fall" then for _, h in pairs(o.f) do if math.abs(h.x - o.x) <= 9 and math.abs(h.y - o.y) <= 11 then out = "fire" end end end
  elseif g.f + g.fo > MAXF then out = "timeout" end
  local left = r(0x6290)
  if left < g.rivets_left and not out then g.acc = g.acc + (g.rivets_left - left); g.rivets_left = left end
  if o.jmp == 0 and not out then
    local fl = floor_of(o.y); if fl > g.top then g.acc = g.acc + (fl - g.top); g.top = fl end
    local hh = 240 - o.y; if hh > g.hmax then g.acc = g.acc + 0.02 * (hh - g.hmax); g.hmax = hh end
  end
  if out == "clear" then g.acc = g.acc + 8 elseif out then g.acc = g.acc - DEATH end
  if g.pre and not out and g.f < #g.pre then
    if g.reroll_at and g.f == g.reroll_at and not os.getenv("ENV_KEEP_DICE") then sp:write_u8(0x6018, math.random(0, 255)); sp:write_u8(0x6019, math.random(0, 255)) end
    if g.reroll_at and g.adv and g.f % K == 0 then features(g.f) end
    apply(g.pre:byte(g.f + 1) - 48); return
  end
  if out or g.f % K == 0 then
    g.acc = g.acc - STEP_COST
    if g.replay and not out then
      local fs, mk = features(g.f)
      local act = replay_act(g.f); if mk[act + 1] == 0 then act = 0 end
      io.write(string.format("d %.3f %d %s\n", g.acc, act, fs)); g.acc = 0
    else
      io.write(string.format("o %d %.3f %s %s\n", out and 1 or 0, g.acc, out or "-", (features(g.f)))); io.flush(); g.acc = 0
    end
    if out then
      if HARVEST and out ~= "clear" and out ~= "timeout" then harvest_back() end
      if VIDREC then
        vgame = vgame + 1
        if VID_ALL or out == "fire" or out == "fall" then
          local fs = {}
          for i = math.max(1, g.f - VID_N + 1), g.f do if vring[i] then fs[#fs + 1] = vring[i] end end
          local vf = io.open(string.format("%s/%s_%d.vid", VIDREC, WORKER, vgame), "wb")
          vf:write(string.format("vid %s %d %s %d %d %d %d %d %d %d\n", WORKER, vgame, out, r(0x6229), r(0x6290), floor_of(o.y), (o.ham ~= 0) and 1 or 0, o.x, o.y, #fs))
          vf:write(table.concat(fs)); vf:close()
        end
        vring = {}
      end
      played = played + 1; if out == "clear" then cleared = cleared + 1 end; last_out = out
      apply(0); g.mask = 0
      local c, v, rest = read_cmd()
      if c ~= "r" then mac:exit(); return end
      new_game(v, rest); return
    end
    if not g.replay then
      if SRCH_SAVE then mac:save(string.format("%s/%s_%d", SRCH_SAVE, WORKER, (g.f // K) % 40)) end
      local c, v, rest = read_cmd()
      while c == "h" do if HARVEST then harvest_back() end; c, v, rest = read_cmd() end
      if c == "m" then g.mask = v; g.raw = true
      elseif c == "a" then g.mask = ACTS[v] or 0; g.jump_for = JUMP_HOLD
      elseif c == "r" then apply(0); new_game(v, rest); return
      else mac:exit(); return end
    end
  end
  if g.replay then local b = g.replay:byte(g.f); apply(b and b - 48 or 0); return end
  local m = g.mask
  if g.jump_for <= 0 and not g.raw then m = m & ~16 end
  g.jump_for = g.jump_for - 1
  apply(m)
end)
