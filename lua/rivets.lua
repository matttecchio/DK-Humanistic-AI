-- The 1-2 rivet board (Matt, 2026-11-15: "start learning how to complete the 1-2 rivets"; human-limited: he can't know what the
-- fireballs will do, only see where they've been; no fireball jumps unless it's life or death; the star pattern).
-- Layout from the board's tile map (video RAM, mirrored: game x = (31 - column) * 8 + 3) and the ROM's ladder check (Mario's x is
-- rounded to his 8 px column, so a ladder can be taken anywhere across it). Mario's y on each girder:
local R = {}
local FLOOR_Y = {240, 200, 160, 120, 80}
-- ladders up from each girder (x of their 8 px column: x .. x+7 counts, centre x+4)
local LADDERS = {{24, 120, 224}, {32, 88, 160, 216}, {40, 120, 208}, {48, 80, 168, 200}}
-- how far Mario can walk on each girder (measured: the bottom stops him at 234; the others from the tile map, kept 3 px in)
local ENDS = {{19, 234}, {27, 229}, {28, 221}, {43, 213}, {51, 205}}   -- (3rd girder: he walks to x 27, measured)
-- rivets: girder, x range (the 8 px column a rivet sits in), name
local RIVETS = {
  {2, 72, 79, "2L"}, {2, 176, 183, "2R"}, {3, 72, 79, "3L"}, {3, 176, 183, "3R"},
  {4, 72, 79, "4L"}, {4, 176, 183, "4R"}, {5, 72, 79, "5L"}, {5, 176, 183, "5R"},
}
-- Matt's star pattern (his later rivet boards, 15 of 21)
local STAR = {"2L", "4L", "5L", "LHAM", "3L", "3R", "2R", "HAM", "4R", "5R"}
-- riv_5r_first (2026-11-22, the experts' order after 2R: 5R up the right first, the middle hammer, 4R last; ours pulls 4R first,
-- which cuts girder 4's right end into a pocket he then has to work from)
local STAR5 = {"2L", "4L", "5L", "LHAM", "3L", "3R", "2R", "HAM", "5R", "4R"}
-- which way each rivet is pulled (Matt's game, frame by frame): the left side is one sweep: 2L walking left, up the left ladders,
-- 4L walking right, up to the 5th girder, 5L walking left, down the left ladders to the bottom hammer, then right with it along
-- the 3rd girder through 3L (the gap opens behind him, so it's never in his way) to 3R
local CROSS = {["2L"] = -1, ["4L"] = 1, ["5L"] = -1, ["3L"] = 1, ["3R"] = 1}
-- (Matt) "LHAM": the bottom hammer (27, 140; a straight jump from the 3rd girder's left end, x 28-33) takes him from left to right
-- along the 3rd girder (3L, 3R), cleaning up fireballs if he's lucky
-- (Matt, 2026-11-15) "HAM": with the left side pulled, take the middle hammer (124, 100: a straight jump from the 4th girder at x
-- 118-130 takes it, measured) and work the right half with it: fireballs smashed there come back on the left, where they're
-- trapped behind the pulled rivets. Holding it he can't climb, so it covers the 4th girder (4R)
local HAM_X, HAM_LO, HAM_HI = 124, 119, 129
-- (2026-11-25, the last falls: he walked to the bottom hammer's x 30, 2 px from girder 3's left end at 28, saw himself at 28 a few
-- frames late, and pressed jump from x 27, off the end: 5 of 10,000 games. He approaches from the right, so the spot is x 32: at
-- the jump's peak his box still reaches the hammer at 30.)
-- (x 32 misses the grab: 17 of 24 taken, late; lo 29 / hi 33 walks to 31 and grabs from 29-31)
local HAMS = {HAM = {fl = 4, lo = 119, hi = 129, x = 124, avail = "ham_mid"}, LHAM = {fl = 3, lo = 29, hi = 33, x = 30, avail = "ham_left"}}
local LEFT, RIGHT, UP, DOWN, JUMP = 1, 2, 4, 8, 16
local WALK = 0.67

local function floor_of(y) local b, bd = 1, 999 for i, fy in ipairs(FLOOR_Y) do if math.abs(fy - y) < bd then b, bd = i, math.abs(fy - y) end end return b end
local function riv(name) local h = HAMS[name]; if h then return {h.fl, h.lo, h.hi, name} end for _, r in ipairs(RIVETS) do if r[4] == name then return r end end end

-- futures per option in his simulator: fewer inside a live-rollout copy (riv_roll_mc_n; the copy is itself one of several dice)
local function MCN() local p = R.params or {}; return (ROLLING and p.riv_roll_mc_n) or p.riv_mc_n or 48 end
function R.new(params)
  R.params = params
  local c = {gone = {}, fire = {}, why = "", plan = 0, jump_until = -1, ham_tried = {}}
  DANGERF = DANGERF or (os.getenv("DANGERLOG") and io.open(os.getenv("DANGERLOG") .. "/dl_" .. (os.getenv("WORKER") or "0") .. ".txt", "a"))
  if os.getenv("SCENLOG") and not SCENF then
    local parts = {}; for w in os.getenv("SCENLOG"):gmatch("[^:]+") do parts[#parts + 1] = w end
    SCENSPEC = {tonumber(parts[1]), tonumber(parts[2]), tonumber(parts[3]), parts[4] or "any", parts[5] == "blocked"}
    SCENF = io.open((os.getenv("SCENLOGDIR") or ".") .. "/sl_" .. (os.getenv("WORKER") or "0") .. ".txt", "a")
  end
  c.game_id = tonumber(os.getenv("GAME_ID_HINT") or "")
  -- the difficulty now (2026-11-30, later levels): it starts at the level number (on screen: "L=05") and steps up one every 2,040
  -- frames on the board to 5 (Matt's observation; the level-1 schedule was hard-coded before the level-5 starts existed)
  local function dnow(o, f) return math.min(5, ((o and o.level) or 1) + (f - (c.f0 or f)) // 2040) end
  -- the fireball speeds his futures use, by difficulty: right, left, down a ladder, up a ladder (px a frame). Rows 1-4 were measured on
  -- level 1 as the difficulty rose; row 5 was an extrapolation until 2026-11-30, when 300 level-5 games measured right 0.79, left
  -- 0.65, down 0.64, up 0.38 (the old row: 0.66 / 0.55 / 1.06 / 0.20). riv_dv5 = {vr, vl, vd, vu} replaces row 5.
  local DVT = {{0.43, 0.36, 0.53 * 0.5, 0.20}, {0.53, 0.46, 0.53, 0.20}, {0.58, 0.48, 0.53 * 1.6, 0.20}, {0.62, 0.52, 0.53 * 1.8, 0.20}, {0.66, 0.55, 0.53 * 2, 0.20}}
  local function dv(d2) if d2 == 5 and params.riv_dv5 then return params.riv_dv5 end; return DVT[d2] end
  -- riv_first_cross (Matt, 2026-11-30, level 5: "go up and take out the first rivet, instead of walking all the way to the middle then
  -- up and back"): 2L crossed rightward (+1) instead of leftward, so the route goes up the left ladder (x 24) straight to it
  if params.riv_first_cross then CROSS["2L"] = params.riv_first_cross end
  params = params or {}
  local SAFE = params.riv_safe or 14        -- px a fireball must stay away from him, beyond its growing allowance
  local SPREAD = params.riv_spread or 0.45  -- px a frame a fireball might come his way (they move about 1 px in 3; allowance for speeding up / turning)
  local LOOK = params.riv_look or 40        -- frames ahead he checks a move for
  local JUMP_AT = params.riv_jump or 10     -- px: a fireball this close on his girder, with nowhere to go, he jumps (life or death)

  -- fireballs as he saw them: position now (age frames old, so moved on by their seen speed) and how fast they were going
  local function fires_now(o, f, age)
    local out = {}
    for _, fb in ipairs(o.f) do
      local h = c.fire[fb.k]
      if not h or f - h.f > 20 or math.abs(fb.x - h.x) > 12 or math.abs(fb.y - h.y) > 12 then c.spawn_f = f end   -- (the spawn clock)
      if not h or f - h.f > 20 then h = {f = f, x = fb.x, y = fb.y, vx = 0, vy = 0}
      else
        local dt = math.max(1, f - h.f)
        h.vx = 0.8 * h.vx + 0.2 * (fb.x - h.x) / dt; h.vy = 0.8 * h.vy + 0.2 * (fb.y - h.y) / dt
        h.f, h.x, h.y = f, fb.x, fb.y
      end
      -- (Matt: know which way every fireball is going) its drift over the last 20 frames, as he saw it: measured, a fireball
      -- that drifted 3+ px one way keeps going that way over the next 40 frames 77-80% of the time
      h.trail = h.trail or {}
      h.trail[#h.trail + 1] = {f = f, x = fb.x, y = fb.y}
      while #h.trail > 1 and f - h.trail[1].f > 20 do table.remove(h.trail, 1) end
      local drift = (#h.trail > 1 and math.abs(h.trail[1].y - fb.y) <= 1 and f - h.trail[1].f >= 14) and (fb.x - h.trail[1].x) or 0
      c.fire[fb.k] = h
      -- riv_freeze (Matt, 2026-11-19: "it's a possibility that the 2nd and 4th will freeze occasionally ... it freezes for two
      -- different lengths of time ... it's okay for him to know that"; measured in 3,000 games: every fireball pauses on a girder
      -- for 60-80 frames; the 2nd and 4th (slots 1 and 3) also freeze for 320-360 frames, almost always at the top of a ladder
      -- going down, only from difficulty 3 on): a 2nd or 4th fireball standing at a ladder top longer than a normal pause is
      -- frozen, with about 336 frames from the start of the stop
      local frozen
      local onfl = false
      for i = 1, 5 do if math.abs(fb.y - FLOOR_Y[i]) <= 3 then onfl = i end end
      if onfl and h.sx == fb.x then h.sf = h.sf or f else h.sx, h.sf = fb.x, f end
      if params.riv_freeze and (fb.k == 1 or fb.k == 3) and onfl and onfl > 1 and h.sf then
        local still = f - h.sf
        local top = false
        for _, lx in ipairs(LADDERS[onfl - 1]) do if fb.x >= lx and fb.x <= lx + 7 then top = true end end
        if top and still >= params.riv_freeze and still < 336 then frozen = 336 - still end
      end
      -- riv_freeze_short (Matt: "knowing about the freeze could help with mario being able to avoid things"; the 2nd and 4th's
      -- own stops come in whole steps of ~56 frames): stopped on a girder this many frames with no hammer out (not a smash
      -- freeze): frozen at least until its next 56-frame mark
      if params.riv_freeze_short and not frozen and (fb.k == 1 or fb.k == 3) and onfl and h.sf and o.ham == 0 then
        local still = f - h.sf
        if still >= params.riv_freeze_short then frozen = 56 - (still % 56) end
      end
      out[#out + 1] = {x = fb.x + h.vx * age, y = fb.y + h.vy * age, vx = h.vx, vy = h.vy, drift = drift, frozen = frozen}
    end
    return out
  end

  -- can he be at (x on girder fl) at frame t from now, as far as fireballs he can see might reach?
  local function clear_at(fires, fl, x, t, onlad)
    local my = FLOOR_Y[fl]
    for _, fb in ipairs(fires) do
      local reach = SAFE + SPREAD * t
      local fx = fb.x + fb.vx * t
      local fy = fb.y + fb.vy * t
      local dy = math.abs(fy - my)
      -- on his girder: along it; on a ladder near him: up or down it as well
      if dy < 12 + SPREAD * t * 0.6 and math.abs(fx - x) < reach then return false end
      if onlad and math.abs(fb.x - x) < 10 and dy < 40 then return false end
    end
    return true
  end

  -- a removed rivet leaves a gap he can't walk across
  local function gap_between(fl, x0, x1)
    for _, r in ipairs(RIVETS) do
      if r[1] == fl and c.gone[r[4]] then
        local cx = (r[2] + r[3]) / 2
        -- crossing the gap's middle, or ending up in it
        if (x0 < cx) ~= (x1 < cx) or math.abs(x1 - cx) < 3 then return r end
      end
    end
  end

  -- girders 2-5 are split by their two rivets (present ones he mustn't walk over unless they're his target; gone ones he can't):
  -- section 0 left of x 76, 1 between, 2 right of x 180; the bottom girder is one piece
  -- (Matt: "you can't cross over kong at the top"; ft1/ft2's 30 "to the last rivet" deaths at x 103 on the top girder walked
  -- into him) Kong stands on the top girder's middle (feet x 115-139; touching him kills from x ~103 / ~151): it splits that
  -- girder's middle section in two, the left half reached by the ladder at 80, the right by the one at 168
  local KONG_L, KONG_R = 102, 152
  local function sec(fl, x)
    if fl == 1 then return 0 end
    if fl == 5 and x >= 76 and x < 180 then return x < 127 and 1 or 3 end
    return x < 76 and 0 or (x < 180 and 1 or 2)
  end
  -- the way to (girder tf, x tx), the target rivet's far side: the cheapest chain of ladders between sections (Dijkstra on walking
  -- distance), as steps {kind = "walk" / "up" / "down", fl, x}
  -- riv_stay_right (Matt: "part of the trick should be to prevent as much as possible from spawning on the right after having
  -- taken out the left side rivets"; measured in 400 games: a new fireball appears on the side opposite Mario, the line exactly at
  -- x 128; after the left sweep 43 still spawned on the right, nearly all with him on the middle ladder at 120 (3rd to 4th
  -- girder) going for the middle hammer): after the sweep, ladders left of the middle cost this much more in his routes, and he
  -- goes for the middle hammer from its right edge (x 128-129, still right of the line)
  local function stay_right()
    -- (Matt: "not a hard and fast rule ... sometimes you gotta take the hammer left up the top to kill something"): a cost, not a
    -- ban, and none with the board full (5 out: nothing can spawn)
    return params.riv_stay_right and c.gone["2L"] and c.gone["4L"] and c.gone["5L"] and c.gone["3L"] and c.gone["3R"] and (c.n_fires or 0) < 5
  end
  -- riv_stay_left (Matt, 2026-11-30, level 5: "never spawn the fireballs on the left before all have spawned"): fireballs spawn on
  -- the side away from him, so during the left sweep, until all five are out, a ladder right of x 128 costs this much more
  local function stay_left()
    return params.riv_stay_left and not c.gone["3L"] and (c.n_fires or 0) < 5
  end
  local function route(fl, x, tf, tx, target, holding)
    local function key(f, s) return f * 10 + s end
    local dist, prev, node = {}, {}, {}
    local start = key(fl, sec(fl, x))
    dist[start] = 0; node[start] = {fl = fl, x = x}
    local done = {}
    local goal
    for _ = 1, 40 do
      local u, ud
      for k, d in pairs(dist) do if not done[k] and (not ud or d < ud) then u, ud = k, d end end
      if not u then break end
      done[u] = true
      local uf, us, ux = u // 10, u % 10, node[u].x
      -- the target: on its girder, in a section beside it (he then walks across it)
      local cr = params.riv_cross ~= false and CROSS[target[4]]
      local from_left, from_right = sec(tf, target[2] - 1), sec(tf, target[3] + 1)
      if target[4] == "SAFE" then
        if uf == tf and us == sec(tf, target[2]) then goal = u; break end
      elseif uf == tf and ((cr == 1 and us == from_left) or (cr == -1 and us == from_right) or (not cr and (us == from_left or us == from_right))) then goal = u; break end
      -- (Matt: you can jump over removed rivets) a pulled rivet's gap joins the sections either side, by a jump from 6 px short
      if params.riv_gap_jump ~= false and not holding then
        for _, r in ipairs(RIVETS) do
          if r[1] == uf and c.gone[r[4]] then
            local cx = (r[2] + r[3]) / 2
            local d = (sec(uf, r[2] - 1) == us) and 1 or ((sec(uf, r[3] + 1) == us) and -1 or 0)
            if d ~= 0 then
              local launch = d == 1 and r[2] - 6 or r[3] + 6
              local landx = launch + d * 21
              local v = key(uf, sec(uf, landx))
              -- (riv_free_mid) with the free pass on, hopping over a gap costs nothing: up the right side, not the middle ladders
              local gcost = (params.riv_free_mid and c.free_right) and 0 or (params.riv_gapjump_cost or 120)
              -- riv_free_hop (Matt's review 6, #2 and #8: "he had time to jump right to the free girder on the right and then go up";
              -- "could have jumped over to the right and gotten out of it faster"): heading for 4R or 5R from girder 2's or 3's middle
              -- with the whole right side (x >= 184 on girders 2-4, and the ladders up it) clear of fireballs, the jump right over
              -- 2R's or 3R's gap costs nothing, so the route goes up the right
              if params.riv_free_hop and d == 1 and (uf == 2 or uf == 3) and (target[4] == "4R" or target[4] == "5R") and c.fires_seen then
                local clear = true
                for _, fb in ipairs(c.fires_seen) do if fb.x >= 184 and fb.y <= FLOOR_Y[2] + 6 and fb.y >= FLOOR_Y[4] - 6 then clear = false end end
                if clear then gcost = 0 end
              end
              -- riv_gap_dyn (Matt, 2026-11-20: "why is hopping a gap with nothing on the other side of it costly?"): the fixed cost
              -- stands for the risk of a 46-frame jump; with no fireball within 64 px of the landing on that girder, or on a ladder
              -- near it, the hop costs only this much
              if params.riv_gap_dyn and c.fires_seen then
                local clear = true
                for _, fb in ipairs(c.fires_seen) do
                  local onlad = true
                  for i = 1, 5 do if math.abs(fb.y - FLOOR_Y[i]) <= 3 then onlad = false end end
                  if math.abs(fb.y - FLOOR_Y[uf]) <= 4 and math.abs(fb.x - landx) < 64 then clear = false end
                  if onlad and math.abs(fb.x - landx) < 40 and math.abs(fb.y - FLOOR_Y[uf]) < 44 then clear = false end
                end
                if clear then gcost = params.riv_gap_dyn end
              end
              local nd = ud + math.abs(launch - ux) + gcost
              -- riv_reroute: the gap jump he's waiting at is blocked: this much dearer, so another way is taken if there is one
              if c.avoid and c.avoid.till > (c.f_now or 0) and c.avoid.kind == "gap" and c.avoid.r == r[4] and c.avoid.fl == uf then nd = nd + params.riv_reroute end
              if not dist[v] or nd < dist[v] then dist[v] = nd; prev[v] = {u = u, x = launch, kind = "jump", d = d}; node[v] = {fl = uf, x = landx} end
            end
          end
        end
      end
      for lf = math.max(1, uf - 1), math.min(4, uf) do
        local other = (lf == uf) and uf + 1 or uf - 1
        for _, lx in ipairs(LADDERS[lf]) do
          local lc = lx + 4
          if sec(uf, lc) == us then
            local v = key(other, sec(other, lc))
            local nd = ud + math.abs(lc - ux) + 40 + ((lc < 128 and stay_right()) and params.riv_stay_right or 0) + ((lc >= 128 and stay_left()) and params.riv_stay_left or 0)
            -- riv_first_ladder (Matt, 2026-11-30, level 5: "go up and take out the first rivet, instead of walking all the way to the
            -- middle then up and back"): from the bottom girder to 2L, any ladder but this one (x 24, the left one) costs more
            if params.riv_first_ladder and uf == 1 and target and target[4] == "2L" and lx ~= params.riv_first_ladder then nd = nd + (params.riv_first_ladder_cost or 60) end
            if c.avoid and c.avoid.till > (c.f_now or 0) and c.avoid.kind == "ladder" and c.avoid.x == lc and (c.avoid.fl == uf or c.avoid.fl == other) then nd = nd + params.riv_reroute end
            -- riv_5r_side (2026-11-23; a quarter of his deaths have one rivet left, mostly 5R): going up to 5R from girder 4, the
            -- ladder whose top is on the far side of 5R from the fireball on the top girder's right stretch costs this much less:
            -- a fireball right of 5R (x > 183) means ladder 168 (he pops 5R at 179 walking right, before meeting it); one left
            -- of 5R (x < 176) means ladder 200
            if params.riv_5r_side and target[4] == "5R" and uf == 4 and other == 5 and (lc == 172 or lc == 204) and c.fires_seen then
              local fr, fl_ = false, false
              for _, fb in ipairs(c.fires_seen) do if math.abs(fb.y - FLOOR_Y[5]) <= 6 and fb.x >= 152 then if fb.x > 183 then fr = true elseif fb.x < 176 then fl_ = true end end end
              if fr and not fl_ and lc == 204 then nd = nd + params.riv_5r_side end
              if fl_ and not fr and lc == 172 then nd = nd + params.riv_5r_side end
            end
            if not dist[v] or nd < dist[v] then dist[v] = nd; prev[v] = {u = u, x = lc, kind = other > uf and "up" or "down"}; node[v] = {fl = other, x = lc} end
          end
        end
      end
    end
    if not goal then return nil end
    local passes = {}
    do local v = goal; while v do passes[#passes + 1] = v; v = prev[v] and prev[v].u end end
    local chain = {}
    local v = goal
    while prev[v] do table.insert(chain, 1, prev[v]); v = prev[v].u end
    local steps = {}
    for _, e in ipairs(chain) do
      steps[#steps + 1] = {kind = "walk", fl = e.u // 10, x = e.x}
      if e.kind == "jump" then steps[#steps + 1] = {kind = "jump", fl = e.u // 10, x = e.x, d = e.d}
      else steps[#steps + 1] = {kind = e.kind, fl = e.kind == "up" and e.u // 10 + 1 or e.u // 10 - 1, x = e.x} end
    end
    if HAMS[target[4]] then steps[#steps + 1] = {kind = "walk", fl = tf, x = (target[4] == "HAM" and stay_right()) and 129 or HAMS[target[4]].x}; return steps, dist[goal], passes end
    if target[4] == "SAFE" then steps[#steps + 1] = {kind = "walk", fl = tf, x = target[2]}; return steps, dist[goal], passes end
    -- across the target rivet to its far side from where he arrives (once he's on its girder, the way he set off across it)
    local ax = (#chain > 0) and node[goal].x or x
    local key2 = target[4]
    -- (fs1's 59 timeouts: he set off for 2R from the right, left the girder, came back at it from the left, and the old memory
    -- put the "far side" on his near side: he stood there "arrived" until the timer ran out) forget it off the girder, and
    -- whenever it would put the far side on the side he's on
    if c.cross and (c.cross.fl ~= tf or (lad or 0) ~= 0 or (#chain > 0)) then c.cross = nil end
    if c.cross and c.cross.name == key2 then
      local cx = (target[2] + target[3]) / 2
      local far0 = (c.cross.from < target[2]) and target[3] + 3 or target[2] - 3
      if math.abs(x - far0) <= 2 or (x < cx) == (far0 < cx) and math.abs(x - cx) > 6 then c.cross = nil end
    end
    if #chain == 0 and c.cross and c.cross.name == key2 then ax = c.cross.from
    elseif #chain == 0 then c.cross = {fl = tf, name = key2, from = x < (target[2] + target[3]) / 2 and target[2] - 1 or target[3] + 1}; ax = c.cross.from end
    local cr = params.riv_cross ~= false and CROSS[key2]
    if cr then ax = (cr == 1) and target[2] - 1 or target[3] + 1 end
    local far = (ax < target[2]) and target[3] + 3 or target[2] - 3
    -- the last rivet: the board ends the moment it comes out (measured: at the rivet's middle, x 76 walking right over 72-79,
    -- 74 walking left), so he only needs to get there, whatever is beyond it
    local last = c.left_seen == 1 and not HAMS[target[4]]
    if last and params.riv_last ~= false then far = (ax < target[2]) and target[2] + 5 or target[2] + 1 end
    steps[#steps + 1] = {kind = "walk", fl = tf, x = far, last = last}
    return steps, dist[goal], passes
  end

  -- ---- the whole-board safety map (Matt, 2026-11-15: "think about the whole board and what paths are opened up") ----
  -- how soon a fireball could be at (girder tf, x tx), over the maze: it walks only within its own stretch (pulled rivets' gaps
  -- stop it), climbs up ladders slowly, and comes down a ladder only towards a spot below it (fireballs go down only when Mario
  -- is below them); speeds as measured (x 1.12, the planner's)
  local function fsec(fl, x) local k = 0; for _, r in ipairs(RIVETS) do if r[1] == fl and c.gone[r[4]] and x > (r[2] + r[3]) / 2 then k = k + 1 end end; return k end
  local function fb_time(fb, tf, tx, VR, VL, VD, VU)
    local ff = floor_of(fb.y)
    local best = math.huge
    local seen = {}
    local queue
    if math.abs(fb.y - FLOOR_Y[ff]) <= 3 then queue = {{fl = ff, x = fb.x, t = 0}}
    else
      -- mid-ladder (the first version snapped it to the nearest girder): on up, slowly, or down if the spot is below
      local above = 1
      for i = 1, 5 do if FLOOR_Y[i] < fb.y then above = i; break end end
      queue = {{fl = above, x = fb.x, t = (fb.y - FLOOR_Y[above]) / VU}}
      if above > 1 then queue[2] = {fl = above - 1, x = fb.x, t = (FLOOR_Y[above - 1] - fb.y) / VD} end
    end
    while #queue > 0 do
      table.sort(queue, function(a, b) return a.t < b.t end)
      local q = table.remove(queue, 1)
      local key = q.fl * 10 + fsec(q.fl, q.x)
      if not seen[key] and q.t < best then
        seen[key] = true
        if q.fl == tf and fsec(tf, tx) == fsec(q.fl, q.x) then
          local d = tx - q.x
          best = math.min(best, q.t + math.abs(d) / (d > 0 and VR or VL))
        end
        for lf = math.max(1, q.fl - 1), math.min(4, q.fl) do
          local up = lf == q.fl
          if up or tf < q.fl then
            for _, lx in ipairs(LADDERS[lf]) do
              local lc = lx + 4
              if fsec(q.fl, lc) == fsec(q.fl, q.x) then
                local d = lc - q.x
                local t = q.t + math.abs(d) / (d > 0 and VR or VL) + 40 / (up and VU or VD)
                queue[#queue + 1] = {fl = up and q.fl + 1 or q.fl - 1, x = lc, t = t}
              end
            end
          end
        end
      end
    end
    return best
  end
  -- how long his route takes, in frames
  local function steps_time(steps, x)
    local t, px = 0, x
    for _, st in ipairs(steps) do
      if st.kind == "walk" then t = t + math.abs(st.x - px) / WALK; px = st.x
      elseif st.kind == "jump" then t = t + 46; px = st.x + st.d * 21
      else t = t + 40 / 0.4 end
    end
    return t
  end

  local decide_inner
  -- riv_jump_hold (2026-11-15): every jump was pressed for one frame, and the game often missed it: of mr5's 198 deaths "in the
  -- air", 129 were standing on the girder, frozen for the jump's length; the barrel player holds jump 3 frames. Held 3 frames
  -- now, and if he's still on the girder 6 frames after the press, he knows it didn't happen and decides again
  -- (RSEARCH, the all-knowing rivet teacher) progress at a spot the search reached: minus his route's cost from there to his
  -- current target (rivets pulled are scored by the search itself)
  function c.progress(px, py, plad, left)
    local tg = c.cur_target
    if os.getenv("RSDBG2") then io.stderr:write(string.format("PROG %d,%d target %s\n", px, py, tg and tg[4] or "none")) end
    if not tg then return 0 end
    local save_cross = c.cross
    -- on a ladder (between girders): the better of going on up or back down, counting the climb left
    local best
    local on = nil
    for i = 1, 5 do if math.abs(py - FLOOR_Y[i]) <= 3 then on = i end end
    for i = 1, 5 do
      if (on and i == on) or (not on and math.abs(py - FLOOR_Y[i]) < 40) then
        local st = route(i, px, tg[1], (tg[2] + tg[3]) // 2, tg, false)
        if st then
          -- the whole way, step by step (the route's own cost leaves out the last walk, across the rivet)
          local len, cx = 0, px
          for _, sp in ipairs(st) do
            if sp.kind == "walk" then len = len + math.abs(sp.x - cx); cx = sp.x
            elseif sp.kind == "jump" then len = len + 60; cx = sp.x + sp.d * 21
            else len = len + 40 end
          end
          local v = len + math.abs(py - FLOOR_Y[i])
          if not best or v < best then best = v end
        end
      end
    end
    c.cross = save_cross
    if not best then return -5000 end
    return -best
  end
  function c.decide_inner(o, f, age)
    if params.riv_jump_hold then
      if c.press_until and f < c.press_until then return c.press end
      local w = decide_inner(o, f, age)
      if w & JUMP ~= 0 then c.press, c.press_until, c.press_f = w, f + 3, f end
      return w
    end
    return decide_inner(o, f, age)
  end
  function decide_inner(o, f, age)
    local me = o.now or o
    local x, y, lad, jmp = me.x, me.y, me.lad, me.jmp
    -- which rivets are gone: 0x6290 counts them down; the one he was walking over when it dropped is the one gone
    if o.rivets_left and c.left_seen and o.rivets_left < c.left_seen then
      local fl = floor_of(y)
      for _, r in ipairs(RIVETS) do if r[1] == fl and x >= r[2] - 6 and x <= r[3] + 6 then c.gone[r[4]] = true; c.pulled = (c.pulled or "") .. string.format("%s@%d ", r[4], f) end end
    end
    c.left_seen = o.rivets_left
    local fires = fires_now(o, f, age)
    c.fires_seen = fires   -- (riv_gap_dyn: the route search looks at them)
    -- a route (list of targets) played out in the imagined futures from where he is: the share of futures touched (nil: no route)
    local function route_p(goals, TT, seed)
      if not (dkh_native and dkh_native.rivsim) then return nil end
      local pts, t, px, py, pf = {}, 0, x, y, floor_of(y)
      local save_cross = c.cross
      local function emit() if t % 4 == 0 then pts[#pts + 1] = t; pts[#pts + 1] = px; pts[#pts + 1] = py end end
      for _, gl in ipairs(goals) do
        local st = route(pf, px, gl[1], (gl[2] + gl[3]) // 2, gl, o.ham ~= 0)
        if not st then c.cross = save_cross; return nil end
        for _, sp in ipairs(st) do
          if sp.kind == "walk" then
            while math.abs(px - sp.x) > WALK and t < TT do px = px + (sp.x > px and WALK or -WALK); t = t + 1; emit() end
            px = sp.x
          elseif sp.kind == "jump" then
            for i = 1, 46 do if t >= TT then break end; if i <= 42 then px = px + sp.d * 0.5 end; t = t + 1; emit() end
          else
            local ty = FLOOR_Y[sp.fl]; px = sp.x
            while math.abs(py - ty) > 0.4 and t < TT do py = py + (ty > py and 0.4 or -0.4); t = t + 1; emit() end
            py, pf = ty, sp.fl
          end
          if t >= TT then break end
        end
        if t >= TT then break end
        pf = gl[1]
      end
      c.cross = save_cross
      while t < TT do t = t + 1; emit() end
      local d2 = dnow(o, f)
      local DV2 = dv(d2)
      local mf = {}
      for _, fb in ipairs(fires) do mf[#mf + 1] = {fb.x, fb.y, fb.vx or 0, fb.vy or 0, fb.frozen or 0} end
      local mg = 0
      for i, nm in ipairs({"2L", "2R", "3L", "3R", "4L", "4R", "5L", "5R"}) do if c.gone[nm] then mg = mg | (1 << (i - 1)) end end
      return dkh_native.rivsim(mf, mg, pts, {n = MCN(), T = TT, seed = seed, vr = DV2[1], vl = DV2[2], vd = DV2[3], vu = DV2[4] or 0.20,
        rx = params.riv_sim_rx, ry = params.riv_sim_ry, turn = params.riv_sim_turn})
    end
    c.n_fires = #o.f
    if params.riv_jump_hold and jmp == 0 and f < c.jump_until and c.press_f and f > c.press_f + 6 and lad == 0 and FLOOR_Y[floor_of(y)] == y then
      c.jump_until = 0; c.pull = nil
    end
    if jmp ~= 0 or f < c.jump_until then
      c.why = "in the air after " .. (c.jump_kind or "a jump")
      if c.kw_air and f < c.kw_air - 6 and jmp ~= 0 then return LEFT end   -- (by Kong: held sideways in the air)
      return 0
    end
    -- the next rivet in the star pattern still there
    local target
    -- riv_order (2026-11-30, level 5): the rivet / hammer order as a setting, e.g. the left hammer first against five fast fireballs
    -- riv_strat directives (2026-12-02, the strategic layer): "hammer" / "next" put that hammer or rivet first in the order while
    -- the directive lasts; the hammer directive also overrides the hammer-skipping rules (it was chosen by rollouts)
    local D = c.directive
    if D and f >= (D.till or 0) then c.directive = nil; D = nil end
    local order = params.riv_order or (params.riv_5r_first and STAR5 or STAR)
    if D and (D.kind == "hammer" or D.kind == "next") and D.name and not c.gone[D.name] then
      local t = {D.name}; for _, n in ipairs(order) do if n ~= D.name then t[#t + 1] = n end end; order = t
    end
    for _, n in ipairs(order) do
      local h = HAMS[n]
      local skip = h and (params.riv_no_ham or o.ham ~= 0 or o[h.avail] == 0 or c.ham_tried[n])
      -- riv_no_lham (2026-11-21: at level 1 the bottom hammer earns 1.5 smashes and holds him on girder 3 for ~10 s while the
      -- difficulty clock runs; two-thirds of his deaths come after the step at 34 s): never take the bottom hammer; riv_lham_if:
      -- take it only with a fireball on girder 3 or on a ladder to it (something to smash), otherwise go straight on to 3L
      if n == "LHAM" and params.riv_no_lham then skip = true end
      -- riv_ham_min_bonus (Matt's review 8, #13: a timeout while carrying the hammer: "ask him why he picked it up with not enough
      -- time to throw it away and finish"): the top hammer isn't taken with the bonus at or under this (hundreds)
      if n == "HAM" and params.riv_ham_min_bonus and o.t and o.t <= params.riv_ham_min_bonus then skip = true end
      if n == "LHAM" and params.riv_lham_if and not skip then
        local worth = false
        for _, fb in ipairs(o.f) do if (math.abs(fb.y - FLOOR_Y[3]) <= 4) or (fb.y > FLOOR_Y[3] - 2 and fb.y < FLOOR_Y[2] + 2 and math.abs(fb.y - FLOOR_Y[3]) > 4) or (fb.y > FLOOR_Y[4] - 2 and fb.y < FLOOR_Y[3] + 2 and math.abs(fb.y - FLOOR_Y[3]) > 4) then worth = true end end
        if not worth then skip = true end
      end
      -- riv_2r_later (traces: after 3R he went down to 2R into fireballs penned in its section and was chased up the right side
      -- for ~1,000 frames; the WR player took 4R before 2R on 3 of 21 boards): with a fireball in 2R's section (the right of the
      -- 2nd girder) or on the ladder down to it, the rest of the right side first, 2R after
      -- riv_3r_late (2026-11-21, the experts' recordings: with the bottom hammer they keep 3R in and stand on girder 3's middle-right,
      -- x 136-176, where fireballs arrive from both sides and from the ladders, and pull 3R only as the hammer runs out, 34 of 39
      -- boards, median 3 s before; they smash 2.8 with it to our 1.5, and each smash sends a fireball to respawn on the left, where
      -- most are trapped): holding the bottom hammer with more than this many frames of it left, 3R waits; meanwhile he heads for
      -- girder 3's middle-right (a waypoint at x 156) and parks there
      if n == "3R" and params.riv_3r_late and o.ham ~= 0 and c.ham_tried["LHAM"] and not c.ham_tried["HAM"] and not c.gone["3R"] and (o.hleft or 0) > params.riv_3r_late then
        skip = true; c.hold3 = true
      elseif n == "3R" then c.hold3 = nil end
      -- riv_2r_pressure (Matt, 2026-11-22: "when he needs to take out the bottom right rivet, but his path is blocked or pressured
      -- heavily by fireballs below him and to the bottom right, as well as the top or right, it makes sense to break the standard
      -- pattern, grab the hammer, and smash things so they get out of his way and re-appear on the left; then take out the bottom
      -- rivet afterwards, or even last"): while 2R is deferred (set below), it's skipped and the middle hammer is taken
      if n == "2R" and c.defer_2r and f < c.defer_2r and not c.gone["2R"] then skip = true end
      if n == "2R" and params.riv_2r_later and not c.gone["2R"] then
        local busy = false
        for _, fb in ipairs(o.f) do if (math.abs(fb.y - 200) < 12 and fb.x >= 184) or (fb.x >= 214 and fb.y > 160 and fb.y < 200) then busy = true end end
        local others = false
        for _, m in ipairs({"4R", "5R"}) do if not c.gone[m] then others = true end end
        if busy and others then skip = true end
      end
      -- (Matt) the middle hammer cleans up more fireballs, but it can cost a lot of time: with a clear, safe way to finish (no
      -- fireball in the upper right, where 4R and 5R are), he takes those instead (decided once, when he gets to it)
      -- riv_free_right (Matt's review 3, 2026-11-15: "he seems to have a free pass to go up the right hand side and take out the two
      -- rivets, but instead he keeps moving back towards the middle ... if he's got a free pass up the right, he should take it"):
      -- every moment the middle hammer is next, check the whole way to 4R and on to 5R by the safety map; if no fireball could
      -- be at any point of it before him (with this many frames to spare), commit to the rivets
      if n == "HAM" and not skip and params.riv_free_right and not c.free_right and not c.gone["4R"] and not c.gone["5R"] then
        local VR0, VL0, VD0, VU0 = params.riv_vr or 0.7, params.riv_vl or 0.56, params.riv_vd or 0.7, params.riv_vu or 0.35
        local save_cross = c.cross
        local free = true
        local fl0, x0, t0 = floor_of(y), x, 0
        for _, nm in ipairs({"4R", "5R"}) do
          local tr = riv(nm)
          local st = route(fl0, x0, tr[1], (tr[2] + tr[3]) // 2, tr, false)
          if not st then free = false; break end
          local px = x0
          for _, stp in ipairs(st) do
            t0 = t0 + steps_time({stp}, px)
            px = stp.x or px
            local sf = stp.fl or fl0
            if FLOOR_Y[sf] then
              for _, fb in ipairs(o.f) do
                if fb_time(fb, sf, px, VR0, VL0, VD0, VU0) < t0 + params.riv_free_right then free = false end
              end
            end
          end
          fl0, x0 = tr[1], px
          if not free then break end
        end
        c.cross = save_cross
        if free then c.free_right = true end
      end
      -- riv_free_zone (Matt: "if there are fireballs in the middle sections and the right is free, he should try the right
      -- side"; the map version above never fired: over an ~8 s route any fireball connected through the maze could get
      -- somewhere on it): where the fireballs are now: none on the right sections of girders 2-5, none on the right-hand
      -- ladders, none in the middle of girder 4 / 5 within this many px of 4R / 5R while it's still in (they'd walk through)
      -- (xa1: it fired in 808 of 3,000 games, saved 55 / lost 157: most losses were on the left of girder 4, his way to 4R going up
      -- the middle, not the right) riv_free_where: only with him on the right (right of the 2R / 3R gaps, girder 2 or 3), and
      -- kept checking until 4R is out: a fireball coming into the right side puts the middle hammer back in his plan
      local fw = params.riv_free_where
      local onright = lad == 0 and x >= 184 and (floor_of(y) == 2 or floor_of(y) == 3)
      -- riv_free_mid (Matt: "I also see him tend to get stuck in the middle part when he could go up the right side"; his #8):
      -- in the middle of girder 2 or 3 with that girder's right rivet out, one hop over its gap puts him on the right: counts too
      if params.riv_free_mid and lad == 0 and x >= 76 and x < 180 and ((floor_of(y) == 2 and c.gone["2R"]) or (floor_of(y) == 3 and c.gone["3R"])) then onright = true end
      if n == "HAM" and fw and c.free_right and not c.gone["4R"] then c.free_right = nil; c.free_recheck = true end
      -- riv_choice_mc (Matt: "go ahead", the imagined futures for the big choices): while the middle hammer is next, his actual
      -- route to it and his actual route up to 4R (then 5R), each played out in the imagined futures over riv_choice_t frames; the
      -- rivets if he survives them more often by this margin (share of futures)
      if n == "HAM" and not skip and params.riv_choice_mc and not c.free_right and not c.gone["4R"] and not c.gone["5R"] and lad == 0
         and dkh_native and dkh_native.rivsim and o.ham == 0 then
        local TT = params.riv_choice_t or 240
        local save_cross = c.cross
        local function plan_pts(targets)
          local pts, t, px, py, pf = {}, 0, x, y, floor_of(y)
          local function emit() if t % 4 == 0 and t <= TT then pts[#pts + 1] = t; pts[#pts + 1] = px; pts[#pts + 1] = py end end
          for _, nm in ipairs(targets) do
            local tr = type(nm) == "table" and nm or riv(nm)
            local st = route(pf, px, tr[1], (tr[2] + tr[3]) // 2, tr, false)
            if not st then return nil end
            for _, sp in ipairs(st) do
              if sp.kind == "walk" then
                while math.abs(px - sp.x) > WALK and t < TT do px = px + (sp.x > px and WALK or -WALK); t = t + 1; emit() end
                px = sp.x
              elseif sp.kind == "jump" then
                for _ = 1, 46 do if t >= TT then break end; px = px + sp.d * 0.5 * ((_ <= 42) and 1 or 0); t = t + 1; emit() end
              else
                local ty = FLOOR_Y[sp.fl]
                px = sp.x
                while math.abs(py - ty) > 0.4 and t < TT do py = py + (ty > py and 0.4 or -0.4); t = t + 1; emit() end
                py, pf = ty, sp.fl
              end
              if t >= TT then return pts end
            end
            pf = tr[1]
          end
          while t < TT do t = t + 1; emit() end
          return pts
        end
        local d2 = dnow(o, f)
        local DV2 = dv(d2)
        local mf = {}
        for _, fb in ipairs(fires) do mf[#mf + 1] = {fb.x, fb.y, fb.vx or 0, fb.vy or 0, fb.frozen or 0} end
        local mg = 0
        for i, nm in ipairs({"2L", "2R", "3L", "3R", "4L", "4R", "5L", "5R"}) do if c.gone[nm] then mg = mg | (1 << (i - 1)) end end
        local a, b = plan_pts({"HAM"}), plan_pts({"4R", "5R"})
        c.cross = save_cross
        if a and b then
          local opt = {n = MCN(), T = TT, seed = f * 41 + 3, vr = DV2[1], vl = DV2[2], vd = DV2[3], vu = DV2[4] or 0.20, rx = params.riv_sim_rx, ry = params.riv_sim_ry, turn = params.riv_sim_turn, bias = params.riv_bias and 1 or 0}
          local pa, pb = dkh_native.rivsim(mf, mg, a, opt), dkh_native.rivsim(mf, mg, b, opt)
          c.choice = string.format("hammer %.2f / rivets %.2f", pa, pb)
          -- (the calibration log, Matt's #5, 2026-11-23: every hammer-or-rivets choice with the simulator's two numbers; "chosen" is
          -- filled in below once the decision is made)
          c.declog = c.declog or {}
          -- (one entry per visit: the first look, then only when the decision flips to the rivets or 120 frames have passed)
          local last = c.declog[#c.declog]
          c.declog_pending = {f = f, kind = "ham", pa = pa, pb = pb, keep = (not last or f - last.f >= 60)}
          -- riv_choice_via (2026-11-19): two more ways to the rivets, through girder 3's middle or up its right stretch; the
          -- safest of all four (a way through: a waypoint he goes to first)
          local bestp, via = pb, nil
          if params.riv_choice_via then
            -- (cv1: 8,419 vs 8,626; the right-stretch way sent him into girder 3's cut-off right end: "mid" = the middle only)
            local wps = params.riv_choice_via == "mid" and {{3, 128, 128, "SAFE"}} or {{3, 128, 128, "SAFE"}, {3, 200, 200, "SAFE"}}
            -- riv_choice_hop (Matt, 2026-11-20: "mario sat in the middle area on the 2nd girder and refused to take a free right hand
            -- side path"): in girder 2's middle with 2R out, also "hop right over 2R's gap onto girder 2's right, then up the right"
            if params.riv_choice_hop and floor_of(y) == 2 and x >= 76 and x < 180 and c.gone["2R"] then wps[#wps + 1] = {2, 205, 205, "SAFE"} end
            for _, wp in ipairs(wps) do
              if not (floor_of(y) == 3 and math.abs(x - wp[2]) < 30) then
                local cpts = plan_pts({wp, "4R", "5R"})
                c.cross = save_cross
                if cpts then
                  local pc = dkh_native.rivsim(mf, mg, cpts, opt)
                  if pc < bestp - 0.02 then bestp, via = pc, wp end
                end
              end
            end
          end
          if c.declog_pending then
            local d = c.declog_pending; d.pb = bestp; d.chosen = (bestp < pa - params.riv_choice_mc) and "rivets" or "hammer"
            if d.keep then d.keep = nil; c.declog[#c.declog + 1] = d end
            c.declog_pending = nil
          end
          if bestp < pa - params.riv_choice_mc then
            c.free_right = true; skip = true
            if via then c.via = {fl = via[1], x = via[2], till = f + 600} end
          end
        end
      end
      if n == "HAM" and not skip and params.riv_free_zone and not c.free_right and not c.gone["4R"] and not c.gone["5R"]
         and (not fw or onright or c.free_recheck) then
        local free = true
        for _, fb in ipairs(o.f) do
          local on = nil
          for k = 2, 5 do if math.abs(fb.y - FLOOR_Y[k]) <= 4 then on = k end end
          if on and fb.x >= 184 then free = false end
          if not on and fb.y < FLOOR_Y[2] + 4 and fb.x >= 196 then free = false end
          if (on == 4 or on == 5) and fb.x >= 176 - params.riv_free_zone and fb.x < 184 then free = false end
        end
        if free then c.free_right = true end
      end
      c.free_recheck = nil
      if n == "HAM" and c.free_right and not c.force_ham then skip = true end
      if n == "HAM" and c.force_ham and not (params.riv_no_ham or o.ham ~= 0 or o[h.avail] == 0 or c.ham_tried[n]) then skip = false end
      if n == "HAM" and not skip and params.riv_skip_ham then
        if c.ham_skip == nil then
          c.ham_skip = true
          for _, fb in ipairs(o.f) do if fb.y <= 170 and fb.x >= params.riv_skip_ham then c.ham_skip = false end end
        end
        skip = c.ham_skip and not c.force_ham
      end
      if D and D.kind == "hammer" and n == D.name and h and o.ham == 0 and o[h.avail] ~= 0 then skip = false end
      if not c.gone[n] and not skip then target = riv(n); break end
    end
    if o.ham ~= 0 and c.grabbing then
      if not c.ham_tried[c.grabbing] then c.ham_at = (c.ham_at or "") .. string.format("%s@%d ", c.grabbing, f) end
      c.ham_tried[c.grabbing] = true
    end
    if not target then c.why = "done"; return 0 end
    c.cur_target = target   -- (RSEARCH; set again below once any detour is chosen)
    -- riv_order_mc (Matt: option 4, the rivet order chosen by the maze): after the left sweep, with two or more of 2R / 4R / 5R left
    -- and a rivet next, each remaining rivet as the next target is played out in the imagined futures (they know the maze: no
    -- fireball crosses a pulled gap) over riv_order_t frames; another if it's safer by the margin; kept until it's out
    if params.riv_order_mc and c.gone["2L"] and c.gone["4L"] and c.gone["5L"] and c.gone["3L"] and c.gone["3R"] and lad == 0 then
      if c.order_pick and c.gone[c.order_pick] then c.order_pick = nil end
      if not c.order_pick and not HAMS[target[4]] and not c.order_tried then
        local left = {}
        for _, nm in ipairs({"2R", "4R", "5R"}) do if not c.gone[nm] then left[#left + 1] = nm end end
        if #left >= 2 then
          c.order_tried = true
          local TT = params.riv_order_t or 300
          local p0 = route_p({target}, TT, f * 61 + 1)
          local best, bp = nil, p0
          for _, nm in ipairs(left) do
            if nm ~= target[4] then
              local p = route_p({riv(nm)}, TT, f * 61 + 1)
              if p and bp and p < bp then best, bp = nm, p end
            end
          end
          if best and p0 and bp < p0 - params.riv_order_mc then c.order_pick = best end
        end
      end
      if c.order_pick and not c.gone[c.order_pick] then target = riv(c.order_pick) end
    end
    if c.order_tried and c.last_left ~= o.rivets_left then c.order_tried = nil end
    c.last_left = o.rivets_left
    -- (Matt's review, 2026-11-15) once the left sweep is done (through 3R), the right side isn't a fixed order: the rivet (or the
    -- middle hammer) with the cheapest way there, counting each fireball in a section the way passes through as a big cost
    local sweep_done = c.gone["2L"] and c.gone["4L"] and c.gone["5L"] and c.gone["3L"] and c.gone["3R"]
    -- chosen once and kept until it's done or out of reach (re-choosing every frame made him dither as fireballs moved: rv14)
    local keep = params.riv_dynamic and c.dyn and not c.gone[c.dyn] and not (HAMS[c.dyn] and (o.ham ~= 0 or c.ham_tried[c.dyn])) and riv(c.dyn)
    if keep then
      local st = route(floor_of(y), x, keep[1], (keep[2] + keep[3]) // 2, keep, o.ham ~= 0)
      if st then target = keep else c.dyn = nil end
    end
    if params.riv_dynamic and sweep_done and lad == 0 and not (keep and c.dyn) then   -- (off by default: rv15-17 lost ~80 of 1,000)
      local fl0 = floor_of(y)
      local best, bc
      for _, n in ipairs({"2R", "4R", "5R", "HAM"}) do
        local h = HAMS[n]
        local ok = not c.gone[n]
        if h then ok = ok and o.ham == 0 and o[h.avail] == 1 and not c.ham_tried[n] end
        if n == "HAM" and ok then   -- the hammer only with fireballs up there to clean up (Matt: it can cost a lot of time)
          local any = false
          for _, fb in ipairs(o.f) do if fb.y <= 170 and fb.x >= (params.riv_skip_ham or 100) then any = true end end
          ok = any
        end
        if ok and not (o.ham ~= 0 and n ~= "4R" and floor_of(y) == 4 and false) then
          local tr = riv(n)
          local st, cost, passes = route(fl0, x, tr[1], (tr[2] + tr[3]) // 2, tr, o.ham ~= 0)
          if st then
            for _, fb in ipairs(o.f) do
              local ff = floor_of(fb.y)
              if math.abs(fb.y - FLOOR_Y[ff]) < 10 then
                for _, k in ipairs(passes) do if k == ff * 10 + sec(ff, fb.x) then cost = cost + (params.riv_fire_cost or 150) end end
              end
            end
            if n == "HAM" then cost = cost + (params.riv_ham_cost or 60) end
            if not bc or cost < bc then best, bc = tr, cost end
          end
        end
      end
      if best then target = best; c.dyn = best[4] end
    end
    local fl = floor_of(y)
    -- escaping to a safe spot (the safety map): until he's there, or it's been 3 s
    if c.escape and (f > c.escape.till or (not c.escape.hold and lad == 0 and fl == c.escape.fl and math.abs(x - c.escape.x) <= 2)) then c.escape = nil end
    if c.escape then target = {c.escape.fl, c.escape.x, c.escape.x, "SAFE"} end
    -- riv_kong_wait (Matt, 2026-11-18: "When he finishes taking out the bottom left rivet and the 2nd one from the top on the
    -- left, maybe he could stand next to kong, and do vertical jumps ... until a fireball either starts to come up on the left
    -- hand side, or the fireballs are all in a better position on the right to grab the hammer and he can run over and smash
    -- them"): after 2L and 4L (5L still in), wait on the top girder just short of Kong (x riv_kong_x) at most riv_kong_wait
    -- frames; he leaves when a fireball on the left half is climbing a ladder, or none is left on the left half
    -- riv_farm (the second world-class video, 2026-11-18: every board, he takes the middle hammer, leaves 4R in and stands on
    -- girder 4 just left of it facing right, smashing what comes up the right-hand ladders and through the 4R spot; each one
    -- respawns on the left, trapped by the pulled left rivets; only as the hammer runs out does he pull 4R and go up to 5R;
    -- Matt's tip from the start: "use the hammer in the middle to hit things while on the right half of the board"): holding
    -- the middle hammer with 4R in, stand at x riv_farm_x on girder 4 until it has riv_farm frames left
    if params.riv_farm and o.ham ~= 0 and c.ham_tried["HAM"] and not c.gone["4R"] and (o.hleft or 0) > params.riv_farm then
      target = {4, params.riv_farm_x or 164, params.riv_farm_x or 164, "SAFE"}
      c.farming = true
    else c.farming = false end
    -- riv_down_mc (2026-11-18, Matt asleep: "do you have other ideas"; 5% of boards die from 3R to 2R): on girder 3's right
    -- stretch after 3R with 2R next, two ways down: his route (the 216 ladder) or back over 3R's gap into the middle and down the
    -- 160 ladder (the expert went down the middle at times); both played out in the imagined futures; the middle if it's safer
    -- by the margin (decided once per visit to the stretch)
    if params.riv_down_mc and target[4] == "2R" and c.gone["3R"] and lad == 0 and fl == 3 and x >= 184 and o.ham == 0 and dkh_native and dkh_native.rivsim then
      if c.down_choice == nil then
        local TT = params.riv_down_t or 240
        local function pts_for(goals)
          local pts, t, px, py, pf = {}, 0, x, y, fl
          local save_cross = c.cross
          for _, gl in ipairs(goals) do
            local st = route(pf, px, gl[1], (gl[2] + gl[3]) // 2, gl, false)
            if not st then c.cross = save_cross; return nil end
            for _, sp in ipairs(st) do
              if sp.kind == "walk" then
                while math.abs(px - sp.x) > WALK and t < TT do px = px + (sp.x > px and WALK or -WALK); t = t + 1; if t % 4 == 0 then pts[#pts + 1] = t; pts[#pts + 1] = px; pts[#pts + 1] = py end end
                px = sp.x
              elseif sp.kind == "jump" then
                for i = 1, 46 do if t >= TT then break end; if i <= 42 then px = px + sp.d * 0.5 end; t = t + 1; if t % 4 == 0 then pts[#pts + 1] = t; pts[#pts + 1] = px; pts[#pts + 1] = py end end
              else
                local ty = FLOOR_Y[sp.fl]; px = sp.x
                while math.abs(py - ty) > 0.4 and t < TT do py = py + (ty > py and 0.4 or -0.4); t = t + 1; if t % 4 == 0 then pts[#pts + 1] = t; pts[#pts + 1] = px; pts[#pts + 1] = py end end
                py, pf = ty, sp.fl
              end
              if t >= TT then c.cross = save_cross; return pts end
            end
            pf = gl[1]
          end
          c.cross = save_cross
          while t < TT do t = t + 1; if t % 4 == 0 then pts[#pts + 1] = t; pts[#pts + 1] = px; pts[#pts + 1] = py end end
          return pts
        end
        local d2 = dnow(o, f)
        local DV2 = dv(d2)
        local mf = {}
        for _, fb in ipairs(fires) do mf[#mf + 1] = {fb.x, fb.y, fb.vx or 0, fb.vy or 0, fb.frozen or 0} end
        local mg = 0
        for i, nm in ipairs({"2L", "2R", "3L", "3R", "4L", "4R", "5L", "5R"}) do if c.gone[nm] then mg = mg | (1 << (i - 1)) end end
        local a = pts_for({riv("2R")})
        local b = pts_for({{3, 164, 164, "SAFE"}, riv("2R")})
        c.down_choice = false
        if a and b then
          local opt = {n = MCN(), T = TT, seed = f * 43 + 5, vr = DV2[1], vl = DV2[2], vd = DV2[3], vu = DV2[4] or 0.20, rx = params.riv_sim_rx, ry = params.riv_sim_ry, turn = params.riv_sim_turn}
          local pa, pb = dkh_native.rivsim(mf, mg, a, opt), dkh_native.rivsim(mf, mg, b, opt)
          if pb < pa - params.riv_down_mc then c.down_choice = true end
          if os.getenv("DOWNDBG") then io.stderr:write(string.format("DOWN f=%d x=%d right %.2f middle %.2f -> %s\n", f, x, pa, pb, tostring(c.down_choice))) end
        end
      end
    elseif fl ~= 3 or lad ~= 0 or x < 184 then
      if not (c.down_choice and fl == 3 and lad == 0 and x >= 76 and x < 180) then c.down_choice = nil end
    end
    -- riv_route_mc (2026-11-19, Matt: "Are you working on something?"; the general form of the choices that won: the hammer
    -- choice, the way down to 2R, the middle way up): after the left sweep, heading for a rivet, about once a second his route is
    -- weighed against going first through each other section of girders 2-5 (left / middle / right; the top girder's middle in
    -- two either side of Kong), each played out in the imagined futures over 240 frames; a way through that's safer by the margin
    -- is a waypoint he goes to first
    if params.riv_route_mc and lad == 0 and o.ham == 0 and target[4] and RIVETS and not HAMS[target[4]] and target[4] ~= "SAFE"
       and c.gone["2L"] and c.gone["4L"] and c.gone["5L"] and c.gone["3L"] and c.gone["3R"] and not c.via2
       and f >= (c.rc_next or 0) and dkh_native and dkh_native.rivsim
       -- (second try: 8 / 16, mostly the timer: detours chained, one after another) one per rivet, none with the timer low
       and not (c.rc_done or {})[target[4]] and (o.t or 99) * 137 > 1500 then
      c.rc_next = f + 60
      local TT = 240
      local function pts_for(goals)
        local pts, t, px, py, pf = {}, 0, x, y, fl
        local save_cross = c.cross
        local function emit() if t % 4 == 0 then pts[#pts + 1] = t; pts[#pts + 1] = px; pts[#pts + 1] = py end end
        for _, gl in ipairs(goals) do
          local st = route(pf, px, gl[1], (gl[2] + gl[3]) // 2, gl, false)
          if not st then c.cross = save_cross; return nil end
          for _, sp in ipairs(st) do
            if sp.kind == "walk" then
              while math.abs(px - sp.x) > WALK and t < TT do px = px + (sp.x > px and WALK or -WALK); t = t + 1; emit() end
              px = sp.x
            elseif sp.kind == "jump" then
              for i = 1, 46 do if t >= TT then break end; if i <= 42 then px = px + sp.d * 0.5 end; t = t + 1; emit() end
            else
              local ty = FLOOR_Y[sp.fl]; px = sp.x
              while math.abs(py - ty) > 0.4 and t < TT do py = py + (ty > py and 0.4 or -0.4); t = t + 1; emit() end
              py, pf = ty, sp.fl
            end
            if t >= TT then c.cross = save_cross; return pts end
          end
          pf = gl[1]
        end
        c.cross = save_cross
        while t < TT do t = t + 1; emit() end
        return pts
      end
      local d2 = dnow(o, f)
      local DV2 = dv(d2)
      local mf = {}
      for _, fb in ipairs(fires) do mf[#mf + 1] = {fb.x, fb.y, fb.vx or 0, fb.vy or 0, fb.frozen or 0} end
      local mg = 0
      for i, nm in ipairs({"2L", "2R", "3L", "3R", "4L", "4R", "5L", "5R"}) do if c.gone[nm] then mg = mg | (1 << (i - 1)) end end
      local opt = {n = MCN(), T = TT, seed = f * 47 + 9, vr = DV2[1], vl = DV2[2], vd = DV2[3], vu = DV2[4] or 0.20, rx = params.riv_sim_rx, ry = params.riv_sim_ry, turn = params.riv_sim_turn}
      local base = pts_for({target})
      if base then
        local p0 = dkh_native.rivsim(mf, mg, base, opt)
        local bestp, bestw, bestpts = p0, nil, nil
        -- (first try: the safest of 13 noisy estimates nearly always beat his route by luck, 9 / 16, detours everywhere): only
        -- with his route clearly dangerous, and a winner re-checked on new futures
        local go = p0 >= (params.riv_route_min or 0.3)
        local WPS = {{2, 44}, {2, 128}, {2, 205}, {3, 44}, {3, 128}, {3, 202}, {4, 56}, {4, 128}, {4, 196}, {5, 62}, {5, 90}, {5, 166}, {5, 192}}
        for _, w in ipairs(WPS) do
          if go and not (w[1] == fl and sec(fl, w[2]) == sec(fl, x)) and not (w[1] == target[1] and sec(w[1], w[2]) == sec(target[1], (target[2] + target[3]) / 2)) then
            local pp = pts_for({{w[1], w[2], w[2], "SAFE"}, target})
            if pp then
              local pw = dkh_native.rivsim(mf, mg, pp, opt)
              if pw < bestp then bestp, bestw, bestpts = pw, w, pp end
            end
          end
        end
        if go and bestw and bestp < p0 - params.riv_route_mc then
          local opt2 = {n = 96, T = TT, seed = f * 53 + 11, vr = DV2[1], vl = DV2[2], vd = DV2[3], vu = DV2[4] or 0.20, rx = params.riv_sim_rx, ry = params.riv_sim_ry, turn = params.riv_sim_turn}
          local q0, qw = dkh_native.rivsim(mf, mg, base, opt2), dkh_native.rivsim(mf, mg, bestpts, opt2)
          if qw < q0 - params.riv_route_mc then
            c.via2 = {fl = bestw[1], x = bestw[2], till = f + 360, for_target = target[4]}
            c.rc_done = c.rc_done or {}; c.rc_done[target[4]] = true
          end
        end
      end
    end
    if c.via2 and (f > c.via2.till or (lad == 0 and fl == c.via2.fl and math.abs(x - c.via2.x) <= 3) or target[4] ~= c.via2.for_target) then c.via2 = nil end
    if c.via2 then target = {c.via2.fl, c.via2.x, c.via2.x, "SAFE"} end
    if c.via and (f > c.via.till or (lad == 0 and fl == c.via.fl and math.abs(x - c.via.x) <= 3) or not c.free_right) then c.via = nil end
    if c.via and (target[4] == "4R" or target[4] == "5R") then target = {c.via.fl, c.via.x, c.via.x, "SAFE"} end
    if c.hold3 and target[4] == "2R" and o.ham ~= 0 then target = {3, params.riv_3r_x or 156, params.riv_3r_x or 156, "SAFE"}; c.why_hold = "holding 3R while the hammer lasts" end
    if c.down_choice and target[4] == "2R" then
      if fl == 3 and lad == 0 and x >= 76 and x < 180 then c.down_choice = nil   -- (in the middle now: his route goes down from here)
      else target = {3, 164, 164, "SAFE"} end
    end
    -- riv_last_mc (2026-11-19, Matt: Mario on girder 4's right, a fireball frozen at the top of that ladder, "He could jump
    -- across, go up and complete that level, but he just sits there"): heading for 4R or 5R on a girder, his route against going
    -- round the other side (5R: through the top girder's middle-right, x 166, or its right, x 192; 4R: girder 4's middle, x 128,
    -- or right, x 196), each played out in the imagined futures over 240 frames; the safest if better by the margin (once per
    -- rivet per girder he's on)
    if params.riv_last_mc and (target[4] == "4R" or target[4] == "5R") and lad == 0 and o.ham == 0 and not c.via3
       and dkh_native and dkh_native.rivsim and (o.t or 99) * 137 > 1200 then
      local key = target[4] .. fl
      c.lm_done = c.lm_done or {}
      if not c.lm_done[key] then
        c.lm_done[key] = true
        local TT = 240
        local function pts_for(goals)
          local pts, t, px, py, pf = {}, 0, x, y, fl
          local save_cross = c.cross
          local function emit() if t % 4 == 0 then pts[#pts + 1] = t; pts[#pts + 1] = px; pts[#pts + 1] = py end end
          for _, gl in ipairs(goals) do
            local st = route(pf, px, gl[1], (gl[2] + gl[3]) // 2, gl, false)
            if not st then c.cross = save_cross; return nil end
            for _, sp in ipairs(st) do
              if sp.kind == "walk" then
                while math.abs(px - sp.x) > WALK and t < TT do px = px + (sp.x > px and WALK or -WALK); t = t + 1; emit() end
                px = sp.x
              elseif sp.kind == "jump" then
                for i = 1, 46 do if t >= TT then break end; if i <= 42 then px = px + sp.d * 0.5 end; t = t + 1; emit() end
              else
                local ty = FLOOR_Y[sp.fl]; px = sp.x
                while math.abs(py - ty) > 0.4 and t < TT do py = py + (ty > py and 0.4 or -0.4); t = t + 1; emit() end
                py, pf = ty, sp.fl
              end
              if t >= TT then c.cross = save_cross; return pts end
            end
            pf = gl[1]
          end
          c.cross = save_cross
          while t < TT do t = t + 1; emit() end
          return pts
        end
        local d2 = dnow(o, f)
        local DV2 = dv(d2)
        local mf = {}
        for _, fb in ipairs(fires) do mf[#mf + 1] = {fb.x, fb.y, fb.vx or 0, fb.vy or 0, fb.frozen or 0} end
        local mg = 0
        for i, nm in ipairs({"2L", "2R", "3L", "3R", "4L", "4R", "5L", "5R"}) do if c.gone[nm] then mg = mg | (1 << (i - 1)) end end
        local opt = {n = MCN(), T = TT, seed = f * 59 + 13, vr = DV2[1], vl = DV2[2], vd = DV2[3], vu = DV2[4] or 0.20, rx = params.riv_sim_rx, ry = params.riv_sim_ry, turn = params.riv_sim_turn}
        local base = pts_for({target})
        if base then
          local p0 = dkh_native.rivsim(mf, mg, base, opt)
          local bestp, bestw = p0, nil
          local wps = target[4] == "5R" and {{5, 166}, {5, 192}} or {{4, 128}, {4, 196}}
          for _, w in ipairs(wps) do
            if not (fl == w[1] and sec(fl, x) == sec(fl, w[2])) then
              local pp = pts_for({{w[1], w[2], w[2], "SAFE"}, target})
              if pp then local pw = dkh_native.rivsim(mf, mg, pp, opt); if pw < bestp then bestp, bestw = pw, w end end
            end
          end
          if bestw and bestp < p0 - params.riv_last_mc then c.via3 = {fl = bestw[1], x = bestw[2], till = f + 420, for_target = target[4]} end
        end
      end
    end
    if c.via3 and (f > c.via3.till or (lad == 0 and fl == c.via3.fl and math.abs(x - c.via3.x) <= 3) or target[4] ~= c.via3.for_target) then c.via3 = nil end
    if c.via3 then target = {c.via3.fl, c.via3.x, c.via3.x, "SAFE"} end
    c.kw_at = false
    if params.riv_kong_wait and not c.kw_done and c.gone["2L"] and c.gone["4L"] and not c.gone["5L"] and o.ham == 0 then
      local KX = params.riv_kong_x or 94
      local leave = false
      if c.kw_from then
        if f - c.kw_from > params.riv_kong_wait then leave = true end
        local left_any = false
        for _, fb in ipairs(fires) do
          if fb.x < 128 then left_any = true end
          local onlad = true
          for i = 1, 5 do if math.abs(fb.y - FLOOR_Y[i]) <= 3 then onlad = false end end
          if onlad and fb.x < 128 and (fb.vy or 0) < -0.05 then leave = true end
        end
        if not left_any then leave = true end
      end
      if leave then c.kw_done = true
      else
        target = {5, KX, KX, "SAFE"}
        if lad == 0 and fl == 5 and math.abs(x - KX) <= 2 then c.kw_from = c.kw_from or f; c.kw_at = true end
      end
    end
    if c.pull and (f > c.pull.till or lad ~= 0 or fl ~= c.pull.fl) then c.pull = nil end
    if c.pull then
      if (c.pull.launch - x) * c.pull.d <= 1 then
        local p = c.pull; c.pull = nil
        c.jump_until = f + 46; c.why = "jump back over the gap"; c.jump_kind = "jumping back over the gap"
        return JUMP | (p.d > 0 and LEFT or RIGHT)
      end
      c.why = "pull and jump back"; return c.pull.d > 0 and RIGHT or LEFT
    end
    local tx = (target[2] + target[3]) // 2
    if lad == 0 then c.climb_dir = nil end
    -- on a ladder he's between two girders: the girder he's heading for counts as his (for routing)
    if lad ~= 0 then
      local lo = 1
      for i = 1, 4 do if y <= FLOOR_Y[i] and y >= FLOOR_Y[i + 1] then lo = i end end
      fl = (target[1] > lo) and lo + 1 or lo
    end
    -- standing in a rivet's column the moment it comes out: carry straight on the way he was going (deciding from there could
    -- stop him over the new gap: rp02 fell through it 980 times in 1,000)
    if lad == 0 then
      for _, r in ipairs(RIVETS) do
        -- any rivet's column, gone or not yet known to be gone (he sees a few frames late: rp02 / rp03 turned back into the new gap)
        if r[1] == fl and x >= r[2] - 1 and x <= r[3] + 1 and c.walk_dir and me.jmp == 0 then
          c.why = "across the gap"; return c.walk_dir
        end
      end
    end
    c.cur_target = target   -- (RSEARCH: progress is measured towards this)
    local steps = route(fl, x, target[1], tx, target, o.ham ~= 0)
    if not steps then c.why = "no route to " .. target[4]; return 0 end
    local s = steps[1]
    if s.kind == "walk" and math.abs(s.x - x) <= 1 and steps[2] then s = steps[2] end
    c.step_x = s.x   -- (SEARCH on the rivet board: the all-knowing search's "his way" follows this)
    c.step_v = (s.kind == "up" and 1) or (s.kind == "down" and -1) or 0
    -- his options: each a short course over the next H frames, judged against every fireball's reach (it can be anywhere within
    -- REACH + V * t of where he last saw it: measured, 99% of the time a fireball moves less than 0.65 px a frame along a girder)
    -- (2026-11-15 sweep, two checks: reach 10 / look 48 -> 4 / 36: 420 -> 593 of 1,000, then 418 -> 577 on fresh games; he was too cautious)
    local REACH, H, CLIMB = params.riv_reach or 4, params.riv_h or 36, 0.4
    -- riv_right (per-stage settings, 2026-11-15): after the left sweep (where nearly all deaths now are), these override the
    -- caution settings: {reach =, h =, safe_w =}
    local RT = params.riv_right and c.gone["2L"] and c.gone["4L"] and c.gone["5L"] and c.gone["3L"] and c.gone["3R"] and params.riv_right
    if RT then REACH, H = RT.reach or REACH, RT.h or H end
    -- a jump is checked through its landing and a little after (42 frames in the air), whatever the look-ahead (with H 36 the
    -- landing went unchecked: mr3's escape jumps all died to fireballs just after landing)
    local JH = params.riv_jump_h or 56
    -- riv_jump_safe: in a jump he can't react for ~46 frames, so the allowance tuned for walking (REACH 4, the drift discount) is
    -- too thin there: this much extra, and no discount for a fireball drifting away
    local JS = params.riv_jump_safe or 0
    -- (sweep 2026-11-15: the measured 90th percentiles x 1.12 did better, 593 -> 625 with the gap-jump cost; second check 577 -> 615)
    local VR, VL, VD, VU = params.riv_vr or 0.7, params.riv_vl or 0.56, params.riv_vd or 0.7, params.riv_vu or 0.35
    -- (Matt: "the difficulty will increase throughout this level ... the fireballs may get faster") measured: the game's
    -- difficulty (0x6380) goes up one every 2,040 frames on the board (34 s, about 13 ticks of the bonus timer, which he can
    -- see); fireballs on girders ~0.9x / 1.1x / 1.2x the average speed at difficulty 1 / 2 / 3, down ladders ~3x faster by 3
    local DIFF = dnow(o, f)
    c.f0 = c.f0 or f
    local DS = ({0.9, 1.1, 1.2, 1.3, 1.4})[DIFF]
    if params.riv_diff then VR, VL, VD, VU = VR * DS, VL * DS, VD * DS, VU * DS end
    local at_lad = {}
    for lf = math.max(1, fl - 1), math.min(4, fl) do
      for _, lx in ipairs(LADDERS[lf]) do if x >= lx and x <= lx + 7 then at_lad[#at_lad + 1] = {dir = lf == fl and UP or DOWN, x = lx + 4} end end
    end
    local function course(kind, arg)
      -- positions every 4 frames from where he is: walking (stops at arg), standing, or climbing (up to the next girder / down to the last)
      local pts = {}
      local ytop, ybot = y, y
      if kind == "climb" then
        for i = 1, 5 do if FLOOR_Y[i] < y - 1 and (ytop == y or FLOOR_Y[i] > ytop) then ytop = FLOOR_Y[i] end end
        for i = 5, 1, -1 do if FLOOR_Y[i] > y + 1 and (ybot == y or FLOOR_Y[i] < ybot) then ybot = FLOOR_Y[i] end end
      end
      for t = 0, math.max(H, params.riv_far_h or 0), 4 do
        local px, py = x, y
        local face
        if kind == "walk" then
          local d = arg > x and 1 or (arg < x and -1 or 0)
          px = x + d * math.min(WALK * t, math.abs(arg - x))
          if d ~= 0 then face = d end
        elseif kind == "climb" then
          py = (arg == UP) and math.max(ytop, y - CLIMB * t) or math.min(ybot, y + CLIMB * t)
        end
        pts[#pts + 1] = {t = t, x = px, y = py, face = face, far = t > H or nil}
      end
      return pts
    end
    local function contact(pts, upto)
      -- first frame a fireball could be touching him on this course (nil: never within H); upto: only up to that frame
      local last_near
      for _, q in ipairs(pts) do if not q.far and q.t <= H then last_near = q end end
      for _, pnt in ipairs(pts) do
        if upto and pnt.t > upto then break end
        -- (walls: Kong, a girder's end, a gap; marked on the course, so accepted risk (time running out) never covers them)
        if params.riv_kong ~= false and math.abs(pnt.y - FLOOR_Y[5]) <= 4 and pnt.x > KONG_L and pnt.x < KONG_R then pts.wall = true; return pnt.t end
        -- riv_far_h (Matt: "perhaps he is not looking far enough ahead?"; looking further the worst-case way froze him: 44 frames
        -- 718 vs 841): beyond H, each fireball where it's actually heading (its smoothed motion), a ladder ending at the girder
        -- it reaches, a girder at its ends, with a little spread
        if pnt.far then
          for _, fb in ipairs(fires) do
            local px, py = fb.x + fb.vx * pnt.t, fb.y + fb.vy * pnt.t
            local f0 = floor_of(fb.y)
            if math.abs(fb.y - FLOOR_Y[f0]) > 3 then   -- on a ladder: as far as the girder it's going to
              local lo, hi = 0, 255
              for i = 1, 5 do if FLOOR_Y[i] < fb.y then lo = math.max(lo, FLOOR_Y[i]) else hi = math.min(hi, FLOOR_Y[i]) end end
              py = math.max(lo, math.min(hi, py)); px = fb.x
            else
              py = FLOOR_Y[f0]; px = math.max(ENDS[f0][1], math.min(ENDS[f0][2], px))
            end
            if math.abs(px - pnt.x) < REACH + (params.riv_far_spread or 0.15) * (pnt.t - H) and math.abs(py - pnt.y) < 10 then return pnt.t end
          end
          goto next_point
        end
        -- riv_under_ladder (Matt's review 4 #5: "he just let the fireball come down on top of him"; the play-out: he waited at
        -- the foot of the 200 ladder while a fireball sat at its top, which it then came down): at the foot of a ladder going
        -- up from his girder with a fireball at its top (on the girder above, within this many px of the ladder), counts as contact
        -- (zr1 / zr2: 7,947 / 7,790 vs 8,325: just being near a ladder's foot, walking past included, counted at once: too wide)
        -- only where the move ends him up, and as the latest contact (the least preferred safe move, not immediate danger)
        -- (zr3 / zr4: 8,301 / 8,260 vs 8,325: the end of a walk to a ladder is its foot, so every approach was marked) only moves
        -- where he stays put (waiting there, Matt's #5)
        if params.riv_under_ladder and o.ham == 0 and pnt == last_near and pts[1].x == pnt.x and pts[1].y == pnt.y then
          local pf = floor_of(pnt.y)
          if math.abs(pnt.y - FLOOR_Y[pf]) <= 2 and pf <= 4 then
            for _, lx in ipairs(LADDERS[pf]) do
              local lc = lx + 4
              if math.abs(pnt.x - lc) <= 10 then
                for _, fb in ipairs(fires) do
                  if math.abs(fb.y - FLOOR_Y[pf + 1]) <= 4 and math.abs(fb.x - lc) <= params.riv_under_ladder then return H end
                end
              end
            end
          end
        end
        for _, fb in ipairs(fires) do
          local smashable = false
          if o.ham ~= 0 and math.abs(fb.y - FLOOR_Y[fl]) < 10 then
            local facing = pnt.face or (me.face or 1)
            smashable = (fb.x - pnt.x) * facing > 0
          end
          -- riv_smash_right (option 5, managing the fireball count; Matt from the start: smash on the right so they respawn on the
          -- left): a smashed fireball comes back on the side opposite him, and after the left sweep three of the four left girder
          -- ends are cut off: so with him left of the middle after the sweep, a fireball isn't smashable (avoid it instead)
          if smashable and params.riv_smash_right and pnt.x < 128 and c.gone["2L"] and c.gone["4L"] and c.gone["5L"] and c.gone["3L"] and c.gone["3R"] then
            smashable = false
          end
          if smashable then goto next_fire end
          -- Matt: fireballs move faster some ways than others. Measured (16-frame runs, 90th percentile): right 0.62 px a frame,
          -- left 0.50, down a ladder 0.62, up a ladder 0.31; heading towards Mario or away makes no difference
          local vx = (pnt.x > fb.x) and VR or VL
          -- drifting away from that side: it comes back at most ~0.3 px a frame (90th percentile: 12 px in 40 frames)
          if params.riv_heading ~= false and not (pnt.jump and JS > 0) and ((pnt.x > fb.x and (fb.drift or 0) <= -3) or (pnt.x < fb.x and (fb.drift or 0) >= 3)) then vx = params.riv_vaway or 0.3 end
          local vy = (pnt.y > fb.y) and VD or VU
          if fb.frozen and pnt.t < fb.frozen then vx, vy = 0, 0 end   -- (riv_freeze: frozen for now: still)
          local dx, dy = math.abs(fb.x - pnt.x), math.abs(fb.y - pnt.y)
          -- (Matt: think of the board as a maze) along a girder, but never across a pulled rivet's gap: fireballs can't cross them
          local walled = params.riv_maze ~= false and dy < 10 and gap_between(floor_of(pnt.y), fb.x, pnt.x)
          if not walled and pnt.pulled and dy < 10 and pnt.pulled[1] == floor_of(pnt.y) then
            local cx = (pnt.pulled[2] + pnt.pulled[3]) / 2
            if (fb.x < cx) ~= (pnt.x < cx) then walled = pnt.pulled end
          end
          if walled and params.riv_maze_edge == false then
            -- (the first maze rule: a fireball across a gap never counts; kept as it was for the sweep's comparisons)
          elseif walled then
            -- it can't cross the gap, but it can come right up to its edge, and from there touch him at the near edge (the
            -- first maze rule ignored this: rs11, maze off, did better)
            local edge = (fb.x > (walled[2] + walled[3]) / 2) and walled[3] + 1 or walled[2] - 1
            if math.abs(pnt.x - edge) < REACH and math.abs(fb.x - edge) <= vx * pnt.t + REACH then return pnt.t end
          elseif dy < 10 and dx < REACH + (pnt.jump and JS or 0) + vx * pnt.t then return pnt.t end   -- along a girder (fireballs change height only on ladders)
          if dx < 9 and dy < REACH + vy * pnt.t then return pnt.t end   -- on a ladder with him (or coming up / down it)
          ::next_fire::
        end
        if lad == 0 and pnt.y == FLOOR_Y[fl] and (pnt.x < ENDS[fl][1] or pnt.x > ENDS[fl][2] or (not pnt.jump and gap_between(fl, x, pnt.x))) then pts.wall = true; return pnt.t end
        ::next_point::
      end
    end
    local hm = HAMS[target[4]]
    if hm and lad == 0 and fl == hm.fl and x >= ((target[4] == "HAM" and stay_right()) and 128 or hm.lo) and x <= hm.hi then
      local save = H; H = 52
      local hit = contact(course("stand"))
      H = save
      -- riv_lham_delay (Matt, 2026-11-17: "delay grabbing the hammer on the left side just a little, to see if you can encourage
      -- the fireballs above and below to sort of move somewhat towards the middle-ish area"): at the bottom hammer's spot, wait
      -- this many frames before jumping for it, while standing there is safe
      if target[4] == "LHAM" and params.riv_lham_delay and not hit then
        c.lham_at = c.lham_at or f
        if f - c.lham_at < params.riv_lham_delay then c.why = "waiting a moment before the bottom hammer"; return 0 end
      end
      -- riv_lham_smart (Matt: "base your wait perhaps on distance / number of fireballs above / below / middle"): wait while a
      -- fireball is close above or below (the girder above or below, or a ladder between, within this many px of him), at most
      -- riv_lham_max frames; grab once they've moved off (towards the middle) or at once if none is close
      if target[4] == "LHAM" and params.riv_lham_smart and not hit then
        c.lham_at = c.lham_at or f
        local close = 0
        for _, fb in ipairs(fires) do
          local onabove = fl < 5 and math.abs(fb.y - FLOOR_Y[fl + 1]) <= 4
          local onbelow = fl > 1 and math.abs(fb.y - FLOOR_Y[fl - 1]) <= 4
          local between = fl > 1 and fl < 5 and fb.y > FLOOR_Y[fl + 1] + 4 and fb.y < FLOOR_Y[fl - 1] - 4 and math.abs(fb.y - FLOOR_Y[fl]) > 4
          -- (Matt: "I don't mean on the left side above and below, I mean anywhere above or below") any fireball not on his girder
          -- that's out on a side, i.e. not yet in the middle sections (between the rivet columns, widened by N px)
          if params.riv_lham_anywhere then
            if math.abs(fb.y - FLOOR_Y[fl]) > 4 and (fb.x < 76 - params.riv_lham_smart or fb.x > 180 + params.riv_lham_smart) then close = close + 1 end
          elseif (onabove or onbelow or between) and math.abs(fb.x - x) < params.riv_lham_smart then close = close + 1 end
        end
        if close > 0 and f - c.lham_at < (params.riv_lham_max or 180) then c.why = "waiting for the fireballs above / below to move off"; return 0 end
      end
      -- riv_lham_arrive (2026-11-23; the log: 36% of games smash nothing with the bottom hammer, with 0.38 fireballs on girder 3 at
      -- the grab against 1.71 in games with two or more smashes; each early smash is worth ~5 points of clear rate; Matt's delay idea
      -- with the right trigger): at the bottom hammer with no fireball on girder 3 but one about to arrive (on a ladder into
      -- girder 3, or within 24 px of such a ladder on girder 2 or 4), wait for it, at most riv_lham_arrive frames, while standing
      -- here is safe; with traffic on girder 3 already, or nothing coming, grab at once
      if target[4] == "LHAM" and params.riv_lham_arrive and not hit then
        c.lham_at = c.lham_at or f
        local on3, coming = false, false
        for _, fb in ipairs(fires) do
          if math.abs(fb.y - FLOOR_Y[3]) <= 4 then on3 = true end
          -- (Matt: "it's okay to grab it if the fireball is going up or down a ladder to meet girder 3; you don't need to wait for it
          -- to get there"): one on a ladder into girder 3 counts as traffic there
          if fb.y > FLOOR_Y[3] + 4 and fb.y < FLOOR_Y[2] - 4 then on3 = true end       -- on a ladder between girders 2 and 3
          if fb.y > FLOOR_Y[4] + 4 and fb.y < FLOOR_Y[3] - 4 then on3 = true end       -- between 3 and 4
          if math.abs(fb.y - FLOOR_Y[2]) <= 4 then for _, lx in ipairs(LADDERS[2]) do if math.abs(fb.x - (lx + 4)) <= 24 then coming = true end end end
          if math.abs(fb.y - FLOOR_Y[4]) <= 4 then for _, lx in ipairs(LADDERS[3]) do if math.abs(fb.x - (lx + 4)) <= 24 then coming = true end end end
        end
        if not on3 and coming and f - c.lham_at < params.riv_lham_arrive then c.why = "waiting for a fireball to reach girder 3 before the hammer"; c.lham_waited = (c.lham_waited or 0) + 1; return 0 end
      end
      -- riv_grab_bold (Matt's review 7, #3: at the top of the hammer's ladder "he should have moved a couple of pixels right, then
      -- jumped left to grab the hammer"; he dithers on the ladder when a fireball is near the spot): the grab is the protection:
      -- jump for the hammer unless contact is within this many frames
      if params.riv_grab_bold and hit and hit > params.riv_grab_bold then hit = nil end
      if not hit then c.jump_until = f + 46; c.grabbing = target[4]; c.why = "jump for the " .. (target[4] == "HAM" and "middle" or "bottom") .. " hammer"; c.jump_kind = c.why; return JUMP end
    end
    local opts = {}
    -- riv_safe_w (the whole board, all the time): how much time to spare where the move leaves him, by the safety map
    local SW = (RT and RT.safe_w) or params.riv_safe_w
    local function spare(pts)
      local e = pts[#pts]
      for i = #pts, 1, -1 do if not pts[i].far then e = pts[i]; break end end   -- (where the near look-ahead leaves him)
      local ef = floor_of(e.y)
      local m = 60
      for _, fb in ipairs(fires) do m = math.min(m, fb_time(fb, ef, e.x, VR, VL, VD, VU) - e.t) end
      return math.max(-60, m)
    end
    -- riv_mc / riv_mc_only (imagined futures, 2026-11-15): the share of futures where a fireball touches him on this course, the
    -- fireballs moved by the odds measured in his own games (native/rivsim.cpp); not while holding a hammer
    local MC = (params.riv_mc or params.riv_mc_only) and o.ham == 0 and dkh_native and dkh_native.rivsim
    local mc_fires, mc_gone
    if MC then
      mc_fires = {}
      for _, fb in ipairs(fires) do mc_fires[#mc_fires + 1] = {fb.x, fb.y, fb.vx or 0, fb.vy or 0, fb.frozen or 0} end
      mc_gone = 0
      for i, nm in ipairs({"2L", "2R", "3L", "3R", "4L", "4R", "5L", "5R"}) do if c.gone[nm] then mc_gone = mc_gone | (1 << (i - 1)) end end
    end
    -- riv_spawn_mc (Matt: "go ahead"; measured: a new fireball every 256 frames while fewer than 5 are out, at a girder end on
    -- the side opposite Mario): the next one goes into the imagined futures (the clock from the spawns he's seen)
    local SPT = -1
    if params.riv_spawn_mc and c.spawn_f and #fires < 5 then SPT = 256 - ((f - c.spawn_f) % 256) end
    local function futures(pts, TT)
      local cr = {}
      for _, q in ipairs(pts) do if not q.far then cr[#cr + 1] = q.t; cr[#cr + 1] = q.x; cr[#cr + 1] = q.y end end
      local DV = dv(DIFF)
      local p = dkh_native.rivsim(mc_fires, mc_gone, cr, {n = MCN(), T = TT or params.riv_mc_t or 90, seed = f * 31 + #opts + 1,
        vr = DV[1], vl = DV[2], vd = DV[3], vu = DV[4] or 0.20, rx = params.riv_sim_rx, ry = params.riv_sim_ry, turn = params.riv_sim_turn, bias = params.riv_bias and 1 or 0, spawn_t = SPT})
      return p
    end
    -- riv_danger_w (Matt: "go ahead with all 4", the learnt danger score): from his own games (tools/danger_rivets.py), how
    -- often each fireball's situation relative to him (on his girder / above / below / on a ladder, x in 8 px, heading, a gap
    -- between) led to that fireball killing him within 90 frames; a move's end spot scored by all of them together
    local function danger_at(pts)
      if not params.riv_danger_w then return nil end
      if c.dtable == nil then
        local ok, t = pcall(dofile, (os.getenv("DKH") or ".") .. "/lua/danger_rivets.lua")
        c.dtable = ok and t or false
      end
      if not c.dtable then return nil end
      local e = pts[1]
      for _, q in ipairs(pts) do if not q.far and q.t <= H then e = q end end
      local function gir(yy) for i = 1, 5 do if math.abs(yy - FLOOR_Y[i]) <= 3 then return i end end return 0 end
      local mg = gir(e.y)
      local surv = 1
      for _, fb in ipairs(fires) do
        local fg = gir(fb.y)
        local rel = (fg > 0 and mg > 0) and ("G" .. (fg - mg)) or ("Y" .. math.max(-8, math.min(8, math.floor((fb.y - e.y) / 8 + 0.5))))
        local dx = math.max(-8, math.min(8, math.floor((fb.x - e.x) / 8 + 0.5)))
        local d0 = math.abs(fb.x - e.x) + math.abs(fb.y - e.y)
        local d1 = math.abs(fb.x + 4 * (fb.vx or 0) - e.x) + math.abs(fb.y + 4 * (fb.vy or 0) - e.y)
        local head = (d1 < d0 - 0.5) and "T" or ((d1 > d0 + 0.5) and "A" or "S")
        local wall = (fg > 0 and fg == mg and gap_between(mg, e.x, fb.x)) and 1 or 0
        local key = (mg > 0 and ("g" .. mg) or "L") .. "|" .. rel .. "|" .. dx .. "|" .. head .. "|" .. wall
        surv = surv * (1 - (c.dtable[key] or 0))
      end
      return 1 - surv
    end
    local function add(name, m, pts, prog) opts[#opts + 1] = {name = name, m = m, hit = contact(pts), prog = prog, safe = SW and spare(pts), pts = pts, mc = MC and futures(pts) or nil} end
    -- riv_park (Matt: with the hammer stand left of the ladder, facing right, the hammer landing over it; barra and player 3 after
    -- 3R: at x 184-195, facing right ~88% of the time, while the bottom hammer lasts): holding a hammer with a ladder next, wait
    -- ~30 px short of it facing it, and walk over as the hammer runs out (o.hleft: frames of hammer left)
    local climb_step
    for _, st2 in ipairs(steps) do if st2.kind == "up" or st2.kind == "down" then climb_step = st2; break end; if st2.kind == "jump" then break end end
    if params.riv_park ~= false and o.ham ~= 0 and lad == 0 and climb_step and climb_step.fl ~= fl and FLOOR_Y[fl] then
      s = climb_step
      local side = (s.x - 30 >= ENDS[fl][1] and not gap_between(fl, s.x, s.x - 30)) and -1 or 1
      -- (Matt's review 8, #16: "stand a little bit to the left of the ladder, so if it ran out with a fireball coming up, he could
      -- quickly move a little forward and press up")
      local park = s.x + side * (params.riv_park_dist or 30)
      local walk_t = math.abs(s.x - x) / WALK
      if (o.hleft or 0) > walk_t + 8 then
        local face_want = -side   -- facing the ladder
        if math.abs(park - x) > 2 then add("to the hammer spot", park > x and RIGHT or LEFT, course("walk", park), 2)
        elseif (me.face or 1) ~= face_want then add("turn to face the ladder", face_want > 0 and RIGHT or LEFT, course("stand"), 2)
        else add("wait with the hammer", 0, course("stand"), 2) end
        -- riv_face (Matt's review 6, #4: "he had smashed the fireball on the left of the gap, but then did not turn around to face
        -- the fireball coming up on the right. Did he forget it was there?"): parked with the hammer, a fireball on his girder
        -- within this many px on the side he's not facing, and nothing closer on the side he is: turn to it
        if params.riv_face then
          local fw = me.face or 1
          local behind, ahead = nil, nil
          for _, fb in ipairs(fires) do
            if math.abs(fb.y - FLOOR_Y[fl]) <= 6 and not gap_between(fl, x, fb.x) then
              local d = math.abs(fb.x - x)
              if (fb.x - x) * fw < 0 and d <= params.riv_face then behind = math.min(behind or 999, d) end
              if (fb.x - x) * fw > 0 then ahead = math.min(ahead or 999, d) end
            end
          end
          if behind and (not ahead or ahead > behind) then add("turn to the fireball behind", fw > 0 and LEFT or RIGHT, course("stand"), 2.5) end
        end
        s = {kind = "parked"}
      end
    end
    -- riv_hunt (Matt, 2026-11-15: "struggling to cover the third girder with the hammer"; and earlier: smash whatever comes up
    -- into his area, take out any fireball on the right before the hammer runs out): holding a hammer, the nearest fireball he can
    -- reach in time on his stretch of girder (no gap between), or climbing a ladder up to it: go and smash it; for one on a ladder,
    -- stand ~10 px beside the ladder top facing it (not under it: they sneak through)
    local hunt_on = params.riv_hunt or (c.directive and c.directive.kind == "hunt" and f < (c.directive.till or 0))
    if (hunt_on or params.riv_smash_across) and o.ham ~= 0 and lad == 0 and FLOOR_Y[fl] then
      local HR = (c.directive and c.directive.kind == "hunt") and (params.riv_strat_hunt_reach or 120) or params.riv_hunt_reach or 80
      local best_h
      for _, fb in ipairs(fires) do
        local spot, eta = nil, 0
        -- riv_smash_across (Matt, 2026-11-22: "mario sat on the right of a gap with a hammer while 2 fireballs sat on the other
        -- side of the gap. Mario can still smash those fireballs across the gap, so it pays for him to do so"): a fireball on his
        -- girder beyond a pulled rivet's gap, within this many px of the gap: stand at the gap's edge on his side facing it; the
        -- hammer reaches 10-22 px in front, across the 8 px gap
        if params.riv_smash_across and math.abs(fb.y - FLOOR_Y[fl]) <= 4 and gap_between(fl, x, fb.x) then
          for _, r in ipairs(RIVETS) do
            if r[1] == fl and c.gone[r[4]] and (r[2] - x) * (r[2] - fb.x) < 0 then   -- the gap lies between him and it
              -- (Matt's review 6, #3 and #5: "walked off the edge with the hammer": 3 px from the gap's edge he fell in: falls went
              -- from 10 to 75 per 10,000 games; 8 px back, the gap's far side is still 16-24 px away, within the hammer's reach)
              local edge = (x < r[2]) and r[2] - (params.riv_smash_across_edge or 5) or r[3] + (params.riv_smash_across_edge or 5)
              local beyond = (x < r[2]) and (fb.x - r[3]) or (r[2] - fb.x)
              -- (sa1: 2.72 smashes but no fewer on the right: he smashed fireballs already penned beyond the left gaps; riv_smash_across_minx:
              -- only a fireball at or right of this x, i.e. one that's in his way)
              -- (Matt: "only smashing things to the right of the left rivets for now if he is on the middle or right sides")
              if beyond <= params.riv_smash_across and not gap_between(fl, x, edge) and fb.x >= (params.riv_smash_across_minx or 0) and x >= (params.riv_smash_across_minx or 0) then spot = edge end
            end
          end
        elseif not hunt_on then
          -- (only the smash across the gap when the hunt itself is off)
        elseif math.abs(fb.y - FLOOR_Y[fl]) <= 4 then spot = fb.x
        elseif fl > 1 and fb.y > FLOOR_Y[fl] + 4 and fb.y < FLOOR_Y[fl - 1] - 2 then
          for _, lx in ipairs(LADDERS[fl - 1]) do
            -- (it must get to the top while he still has the hammer: measured climbing 0.20 px/frame)
            if fb.x >= lx - 1 and fb.x <= lx + 8 then local lc = lx + 4; spot = lc + ((x >= lc) and 10 or -10); eta = (fb.y - FLOOR_Y[fl]) / 0.2 end
          end
        end
        -- riv_hunt_lure (2026-11-21, the experts' recordings: with the bottom hammer they stand beside the foot of a ladder on
        -- girder 3 facing it, x 136 by ladder 120 and x 192 by ladder 208, and smash 2.8 to our 1.5): a fireball on the girder
        -- above within this many px of a ladder down to his girder comes down it 22% of each visit while he's below: stand ~12 px
        -- beside its foot facing it; eta: along the girder above, then the descent (~0.5 px a frame over 40 px)
        if not spot and params.riv_hunt_lure and fl <= 4 and math.abs(fb.y - FLOOR_Y[fl + 1]) <= 4 then
          local bestd
          for _, lx in ipairs(LADDERS[fl]) do
            local lc = lx + 4
            if math.abs(fb.x - lc) <= params.riv_hunt_lure and (not bestd or math.abs(fb.x - lc) < bestd) then
              bestd = math.abs(fb.x - lc); spot = lc + ((x >= lc) and 12 or -12); eta = bestd / 0.45 + 80
            end
          end
        end
        if spot and spot > ENDS[fl][1] and spot < ENDS[fl][2] and not gap_between(fl, x, spot) and math.abs(spot - x) <= HR then
          local tw = math.abs(spot - x) / WALK
          -- riv_hunt_right (Matt: smash on the right side if possible, so the fireballs reappear on the left): a smash with
          -- him on the left half counts as this many frames further away
          local rank = tw + ((spot < 128) and (params.riv_hunt_right or 0) or 0)
          if (o.hleft or 0) > math.max(tw, eta) + 20 and (not best_h or rank < best_h.rank) then best_h = {spot = spot, tw = tw, rank = rank, fbx = fb.x} end
        end
      end
      if best_h then
        local fw = best_h.fbx > x and 1 or -1
        if math.abs(best_h.spot - x) > 2 then add("hunt with the hammer", best_h.spot > x and RIGHT or LEFT, course("walk", best_h.spot), 3)
        elseif (me.face or 1) ~= fw then add("turn to the fireball", fw > 0 and RIGHT or LEFT, course("stand"), 3)
        else add("cover the ladder with the hammer", 0, course("stand"), 3) end
        s = {kind = "parked"}
      end
    end
    if s.kind == "parked" then
      -- (options above)
    elseif s.kind == "jump" and lad == 0 and math.abs(s.x - x) <= 2 then
      -- his route jumps a pulled rivet's gap here: one option among the others, judged the same way (flight and landing)
      local pts = {}
      for t = 0, math.max(H, JH), 4 do pts[#pts + 1] = {t = t, x = x + s.d * 0.5 * math.min(t, 42), y = FLOOR_Y[fl], face = s.d, jump = true} end
      local ghit = contact(pts)
      -- riv_gap_landing (2026-11-22; hp1: the deadliest single act is the gap jump right over 2R / 3R from x 160-175, ~100
      -- deaths: he lands on a stretch a fireball is already on or coming to by its ladder, is cornered there with the gap behind
      -- him, and dies in the escape jump back): a fireball on the landing stretch within this many px of the landing, or on a
      -- ladder into that stretch, makes the jump unsafe (contact 24) so he waits for it to clear instead
      if params.riv_gap_landing then
        local land = x + s.d * 21
        local lo, hi = ENDS[fl][1], ENDS[fl][2]
        for _, r in ipairs(RIVETS) do if r[1] == fl and c.gone[r[4]] then if r[3] < land and r[3] > lo then lo = r[3] + 1 end; if r[2] > land and r[2] < hi then hi = r[2] - 1 end end end
        for _, fb in ipairs(fires) do
          local onst = math.abs(fb.y - FLOOR_Y[fl]) <= 4 and fb.x >= lo and fb.x <= hi and math.abs(fb.x - land) <= params.riv_gap_landing
          local onlad = false
          if math.abs(fb.y - FLOOR_Y[fl]) > 4 and math.abs(fb.y - FLOOR_Y[fl]) < 44 and fb.x >= lo - 4 and fb.x <= hi + 4 then
            for _, lx in ipairs(LADDERS[fl] or {}) do if fb.y < FLOOR_Y[fl] and fb.x >= lx - 1 and fb.x <= lx + 8 then onlad = true end end
            if fl > 1 then for _, lx in ipairs(LADDERS[fl - 1] or {}) do if fb.y > FLOOR_Y[fl] and fb.x >= lx - 1 and fb.x <= lx + 8 then onlad = true end end end
          end
          if onst or onlad then ghit = math.min(ghit or 24, 24) end
        end
      end
      opts[#opts + 1] = {name = "jump the gap to " .. target[4], m = JUMP | (s.d > 0 and RIGHT or LEFT), hit = ghit, prog = 2, jump = true, pts = pts, mc = MC and futures(pts) or nil}
    elseif s.kind == "jump" then
      add("to the gap", s.x > x and RIGHT or LEFT, course("walk", s.x), 2)
    elseif lad ~= 0 then
      -- on a ladder: on towards the girder his route wants, back the other way, or hold
      local want_up = s.kind == "up" or (s.kind == "walk" and FLOOR_Y[s.fl] < y)
      if s.kind == "down" then want_up = false end
      add(want_up and "climb on up" or "climb on down", want_up and UP or DOWN, course("climb", want_up and UP or DOWN), 2)
      -- riv_wait_above (Matt's review 10, #3/#5/#9, level 5: "wait to see what the fireball above would do"): climbing on up with a
      -- fireball on the girder above within this many px of the ladder's top counts as unsafe (contact 24), so he holds or backs
      -- down until it has shown which way it goes
      if params.riv_wait_above and want_up then
        local gy   -- the girder the climb heads to: the nearest one above him (floor_of is the nearest either way)
        for i = 1, 5 do if FLOOR_Y[i] < y - 1 and (not gy or FLOOR_Y[i] > gy) then gy = FLOOR_Y[i] end end
        for _, fb in ipairs(fires) do
          if gy and math.abs(fb.y - gy) <= 6 and math.abs(fb.x - x) <= params.riv_wait_above then
            local o = opts[#opts]; if o and o.name == "climb on up" then o.hit = math.min(o.hit or 24, 24); o.name = "climb on up (fireball above)" end
            break
          end
        end
      end
      -- riv_ladder_off: when going on isn't clear, getting off the ladder (back) beats hanging on it (traces: he held for
      -- hundreds of frames between fireballs above and below until one reached him)
      local off = params.riv_ladder_off ~= false
      add(want_up and "back down" or "back up", want_up and DOWN or UP, course("climb", want_up and DOWN or UP), off and 1 or 0)
      -- riv_ladder_commit (Matt: he hesitates on ladders; better off on a floor, top or bottom): no holding mid-ladder
      if not params.riv_ladder_commit then add("hold on the ladder", 0, course("stand"), off and 0 or 1) end
      -- riv_ladder_room (2026-11-22, the second decision diff: in 7 of 28 escapable deaths he was on a ladder near its end with
      -- both ways on unsafe and went on anyway; the move that lived was to stay on the ladder while the fireball passed on the
      -- girder: mid-ladder only a fireball on that ladder can touch him, 6 px from a girder he's still in reach): go to the
      -- ladder's middle and hold; ranked below getting off (so only when both ways on are unsafe), judged like any other move
      -- (lr1: holding until a way on looked safe lost, 19 deaths on the ladder; riv_ladder_room_max: a hold lasts at most this many
      -- frames per ladder visit, like the 45-frame pause the measurement found robust)
      if c.room_since and lad == 0 then c.room_since = nil end
      local room_ok = params.riv_ladder_room and (not params.riv_ladder_room_max or not c.room_since or f - c.room_since < params.riv_ladder_room_max)
      if room_ok then
        local ytop, ybot = y, y
        for i = 1, 5 do if FLOOR_Y[i] < y - 1 and (ytop == y or FLOOR_Y[i] > ytop) then ytop = FLOOR_Y[i] end end
        for i = 5, 1, -1 do if FLOOR_Y[i] > y + 1 and (ybot == y or FLOOR_Y[i] < ybot) then ybot = FLOOR_Y[i] end end
        if ytop < y and ybot > y then
          local mid = (ytop + ybot) / 2
          local pts = {}
          for t = 0, H, 4 do
            local py = (y > mid) and math.max(mid, y - 0.5 * t) or math.min(mid, y + 0.5 * t)
            pts[#pts + 1] = {t = t, x = x, y = py}
          end
          local m = (y > mid + 2) and UP or ((y < mid - 2) and DOWN or 0)
          opts[#opts + 1] = {name = "hold mid-ladder", m = m, hit = contact(pts), prog = 0.5, pts = pts, mc = MC and futures(pts) or nil, room = true}
        end
      end
    elseif s.kind == "walk" and s.last and params.riv_last ~= false then
      local pts = course("walk", s.x)
      opts[#opts + 1] = {name = "to the last rivet", m = s.x > x and RIGHT or (s.x < x and LEFT or 0), hit = contact(pts, math.abs(s.x - x) / WALK + 2), prog = 3, pts = pts, mc = MC and futures(pts) or nil}
    elseif s.kind == "walk" then add("to " .. target[4], s.x > x and RIGHT or (s.x < x and LEFT or 0), course("walk", s.x), 2)
      -- riv_pullback (Matt, 2026-11-15: he stood left of 2R "just kinda chilling instead of crossing over to remove the rivet and
      -- then having him jump back"): across the rivet, pull it, a step onto the far side, and straight back over the new gap
      if params.riv_pullback and lad == 0 and o.ham == 0 and s.fl == fl and not HAMS[target[4]] and target[1] == fl then
        local d = s.x > x and 1 or -1
        -- jumping back starts where an ordinary crossing stops (3 px past the gap; a forward gap jump needs 6 to clear it, a
        -- jump back from the edge clears it whole: the first version took him 6 px on and never won)
        local launch = d == 1 and target[3] + 3 or target[2] - 3
        local land = launch - d * 21
        local pull_x = d == 1 and target[2] + 4 or target[2] + 2   -- measured: it comes out at x 76 walking right, 74 walking left
        -- riv_pullback_far (Matt, 2026-11-22: "if a fireball is on one side of a rivet and Mario is on the other, he will often
        -- refuse to walk towards the fireball and take out the rivet and quickly jump back even if he'd have time"; pb3 offered
        -- the move with or without a fireball there and lost): only with a fireball on his girder beyond the rivet, within this
        -- many px of it, and none on his own side of the rivet; the usual contact check says whether there's time
        local wanted = true
        if params.riv_pullback_far then
          local far, near = false, false
          for _, fb in ipairs(fires) do
            if math.abs(fb.y - FLOOR_Y[fl]) <= 6 then
              -- (pb4: 57 deaths at the rivet itself, the fireball arriving as he did; it turns towards him 66-74% of the time, so
              -- its heading now means little: riv_pullback_margin: it must be far enough beyond the rivet that, coming at full
              -- speed from now, it can't reach the rivet before he's pulled it and is in the air, plus this many frames)
              local tneed = math.abs(launch - x) / WALK + (params.riv_pullback_margin or 0)
              if (fb.x - pull_x) * d > 0 and math.abs(fb.x - pull_x) <= params.riv_pullback_far and math.abs(fb.x - pull_x) >= tneed * 0.6 then far = true end
              if (fb.x - pull_x) * d <= 0 then near = true end
            end
          end
          wanted = far and not near
        end
        if wanted and math.abs(launch - x) <= 60 and (launch - x) * d > 0 and launch > ENDS[fl][1] and launch < ENDS[fl][2] and land > ENDS[fl][1] and land < ENDS[fl][2] then
          local w = math.abs(launch - x) / WALK
          local pts = {}
          for t = 0, math.max(H, JH + w), 4 do
            local px = (t < w) and (x + d * WALK * t) or (launch - d * 0.5 * math.min(t - w, 42))
            -- once it's pulled, fireballs beyond it can't cross (the maze), though it isn't in c.gone yet
            pts[#pts + 1] = {t = t, x = px, y = FLOOR_Y[fl], face = (t < w) and d or -d, jump = t >= w,
              pulled = ((t >= w) or (px - pull_x) * d >= 0) and target or nil}
          end
          opts[#opts + 1] = {name = "pull " .. target[4] .. " and jump back", m = d > 0 and RIGHT or LEFT, hit = contact(pts), prog = 2, pts = pts, mc = MC and futures(pts) or nil,
            pull = {fl = fl, launch = launch, d = d, till = f + w + 30}}
        end
      end
    elseif math.abs(s.x - x) <= 3 and o.ham == 0 then add(s.kind .. " to " .. target[4], s.kind == "up" and UP or DOWN, course("climb", s.kind == "up" and UP or DOWN), 2)
    elseif math.abs(s.x - x) <= 3 then add("wait for the hammer to run out", 0, course("stand"), 1)
    else
      add("to the ladder", s.x > x and RIGHT or LEFT, course("walk", s.x), 2)
      -- riv_ladder_busy (Matt's review 3, #4-#6: the hammer ran out and he walked under the ladder a fireball was coming down;
      -- the 36-frame look-ahead saw it a few frames too late): a fireball anywhere on that ladder counts as contact on arrival
      if params.riv_ladder_busy and FLOOR_Y[s.fl] then
        local ya, yb = math.min(FLOOR_Y[fl], FLOOR_Y[s.fl]), math.max(FLOOR_Y[fl], FLOOR_Y[s.fl])
        for _, fb in ipairs(fires) do
          if math.abs(fb.x - s.x) <= 6 and fb.y > ya + 2 and fb.y < yb - 2 then
            local o3 = opts[#opts]; local ta = math.abs(s.x - x) / WALK
            if not o3.hit or o3.hit > ta then o3.hit = math.max(0, math.floor(ta)) end
          end
        end
      end
    end
    -- riv_gap_landing_esc (Matt's review 7, #4 / #7 / #8: "he should never jump INTO a fireball"; jp3 gated the route's gap jump
    -- only and the deaths moved to the escape jump over the same gap): the same landing check for the escapes: a fireball on the
    -- landing stretch within this many px of the landing, or on a ladder into it, makes the escape unsafe (contact 24)
    local function landing_busy(fl_, land, d)
      local lo, hi = ENDS[fl_][1], ENDS[fl_][2]
      for _, r in ipairs(RIVETS) do if r[1] == fl_ and c.gone[r[4]] then if r[3] < land and r[3] > lo then lo = r[3] + 1 end; if r[2] > land and r[2] < hi then hi = r[2] - 1 end end end
      for _, fb in ipairs(fires) do
        if math.abs(fb.y - FLOOR_Y[fl_]) <= 4 and fb.x >= lo and fb.x <= hi and math.abs(fb.x - land) <= params.riv_gap_landing_esc then return true end
        if math.abs(fb.y - FLOOR_Y[fl_]) > 4 and math.abs(fb.y - FLOOR_Y[fl_]) < 44 and fb.x >= lo - 4 and fb.x <= hi + 4 then
          for _, lx in ipairs(LADDERS[fl_] or {}) do if fb.y < FLOOR_Y[fl_] and fb.x >= lx - 1 and fb.x <= lx + 8 then return true end end
          if fl_ > 1 then for _, lx in ipairs(LADDERS[fl_ - 1] or {}) do if fb.y > FLOOR_Y[fl_] and fb.x >= lx - 1 and fb.x <= lx + 8 then return true end end end
        end
      end
      return false
    end
    if lad == 0 and o.ham == 0 then
      -- (Matt's review) cornered by a pulled rivet's gap: jump across it to get away
      for _, r in ipairs(RIVETS) do
        if r[1] == fl and c.gone[r[4]] then
          local d = (x < r[2]) and 1 or -1
          local launch = d == 1 and r[2] - 6 or r[3] + 6
          local GR = params.riv_gap_reach or 4
          -- riv_gap_reach_3r (the computer's review: after 3R, on girder 3's right stretch with a fireball coming at him there
          -- or up the 216 ladder, jumping back left over 3R's gap saved him; he was 10-30 px from the take-off spot, outside the
          -- 4 px he looks for it): for 3R's gap only, the whole stretch
          if r[4] == "3R" and params.riv_gap_reach_3r then GR = params.riv_gap_reach_3r end
          if c.urgent then GR = 200 end
          if math.abs(x - launch) > 4 and math.abs(x - launch) <= GR and (launch - x) * d >= 0 then
            -- (Matt: jump back over pulled rivets when it's free over there) a few px short: walk to the edge, then jump
            local w = math.abs(launch - x) / WALK
            local pts = {}
            for t = 0, math.max(H, JH + w), 4 do
              local px = (t < w) and (x + d * WALK * t) or (launch + d * 0.5 * math.min(t - w, 42))
              pts[#pts + 1] = {t = t, x = px, y = FLOOR_Y[fl], face = d, jump = t >= w}
            end
            local ehit = contact(pts)
            if params.riv_gap_landing_esc and landing_busy(fl, launch + d * 21, d) then ehit = math.min(ehit or 24, 24) end
            opts[#opts + 1] = {name = "to the gap, to escape over it", m = d > 0 and RIGHT or LEFT, hit = ehit, prog = 0, pts = pts, mc = MC and futures(pts) or nil}
          end
          if math.abs(x - launch) <= 4 then
            local pts = {}
            for t = 0, math.max(H, JH), 4 do pts[#pts + 1] = {t = t, x = x + d * 0.5 * math.min(t, 42), y = FLOOR_Y[fl], face = d, jump = true} end
            local ehit2 = contact(pts)
            if params.riv_gap_landing_esc and landing_busy(fl, x + d * 21, d) then ehit2 = math.min(ehit2 or 24, 24) end
            opts[#opts + 1] = {name = "escape over the gap", m = JUMP | (d > 0 and RIGHT or LEFT), hit = ehit2, prog = 0, jump = true, pts = pts, mc = MC and futures(pts) or nil}
          end
        end
      end
    end
    -- riv_plan_jump (Matt, 2026-11-16: "Test a limited version"; the second computer review found a jump over a fireball 2-4 s
    -- before a death saved him in 9 of its 10 biggest groups, with other moves still open; Matt's rule otherwise: no fireball
    -- jumps unless it's life or death): only after the left sweep, on a girder without a hammer, with exactly one fireball within
    -- 60 px on his stretch (no gap between) heading straight at him, a jump straight up and one over it are two more moves, judged
    -- by the same checks (in the air over the middle of the jump he's above anything on the girder)
    if params.riv_plan_jump and lad == 0 and o.ham == 0 and FLOOR_Y[fl] and c.gone["2L"] and c.gone["4L"] and c.gone["5L"] and c.gone["3L"] and c.gone["3R"] then
      local near, other = nil, false
      for _, fb in ipairs(fires) do
        if math.abs(fb.y - FLOOR_Y[fl]) <= 4 and math.abs(fb.x - x) <= 60 and not gap_between(fl, x, fb.x) then
          if near then other = true else near = fb end
        end
      end
      if near and not other then
        local toward = (near.x > x and (near.vx or 0) < -0.1) or (near.x < x and (near.vx or 0) > 0.1)
        if toward then
          for _, d in ipairs({0, near.x > x and 1 or -1}) do
            local land = x + d * 21
            if land > ENDS[fl][1] and land < ENDS[fl][2] and not gap_between(fl, x, land) then
              local pts = {}
              for t = 0, math.max(H, JH), 4 do
                local air = t >= 8 and t <= 34
                pts[#pts + 1] = {t = t, x = x + d * 0.5 * math.min(t, 42), y = air and FLOOR_Y[fl] - 16 or FLOOR_Y[fl], face = d ~= 0 and d or nil, jump = true}
              end
              opts[#opts + 1] = {name = d == 0 and "jump the fireball (planned, straight)" or "jump over the fireball (planned)", m = JUMP | (d > 0 and RIGHT or (d < 0 and LEFT or 0)),
                hit = contact(pts), prog = 1, jump = true, pts = pts, mc = MC and futures(pts) or nil}
            end
          end
        end
      end
    end
    -- riv_last_jump (Matt, 2026-11-21: "if jumping to 100% gets that rivet out during the jump it's fine"): the board ends the
    -- moment the last rivet comes out, in the air too (tested on his deaths 64949 / 66729: a jump left over 5R cleared mid-jump
    -- at x 179 where walking the same way died), so a fireball beside the rivet doesn't matter then. On the last rivet's girder,
    -- a jump whose path crosses the rivet's middle (it pops at 76 going right, 74 going left, of 72-79), judged only up to the
    -- crossing; ranked above walking to it
    if params.riv_last_jump and lad == 0 and o.ham == 0 and c.left_seen == 1 and not HAMS[target[4]] and target[1] == fl then
      local mid = (target[2] + target[3]) // 2 + (x < target[2] and 1 or -1)
      local d = mid > x and 1 or -1
      local dist = math.abs(mid - x)
      if dist >= 3 and dist <= 19 then
        -- (lj1, 8,676 vs 8,722, saved 7 / lost 53: with the air marked 16 px up, a fireball between him and the rivet didn't count,
        -- so he jumped through fireballs to reach it, which Matt's rule forbids: the path is checked at girder height, so the jump
        -- only goes when the way to the rivet is clear; what's beyond the rivet doesn't matter)
        local pts = {}
        for t = 0, math.max(H, JH), 4 do
          pts[#pts + 1] = {t = t, x = x + d * 0.5 * math.min(t, 42), y = FLOOR_Y[fl], face = d, jump = true}
        end
        -- (the ROM, 1A33: the rivet latches when Mario's x is exactly 75 or 179, in the air too, and pops the frame he leaves it;
        -- lj3's 27 deaths were all at x 180, a fireball sitting on the rivet touching him a pixel short of it, so the path is
        -- checked 8 frames past the crossing: a fireball on the rivet itself counts, one beyond it doesn't)
        opts[#opts + 1] = {name = "jump over the last rivet", m = JUMP | (d > 0 and RIGHT or LEFT), hit = contact(pts, dist / 0.5 + 8), prog = 4, jump = true, pts = pts, mc = MC and futures(pts) or nil}
      end
    end
    if lad == 0 then
      add("wait", 0, course("stand"), 1)
      if o.ham == 0 then for _, l in ipairs(at_lad) do add(l.dir == UP and "escape up" or "escape down", l.dir, course("climb", l.dir), 0) end end
      -- (Matt, 2026-11-24: "we need to eliminate falls"; game 82820: backing off left at the bottom hammer, he walked to x 27, past
      -- girder 3's end at 28, and dropped: 26 of ex30's 30,000 games. The ends are the last standable pixel; stop 4 px short.)
      add("back off left", LEFT, course("walk", ENDS[fl][1] + (params.riv_end_margin or 4)), 0)
      add("back off right", RIGHT, course("walk", ENDS[fl][2] - (params.riv_end_margin or 4)), 0)
    end
    -- clear for the whole look: the most progress; else the one clear longest
    local best
    -- riv_sticky (traces: he switched between down, back up and hold every 15-30 frames on a ladder for ~300 frames, getting
    -- nowhere): the move he's already making is favoured: a small bonus when all are clear, and S frames of margin when not
    -- riv_urgent (Matt's review 4, #2-#4: with the timer nearly out, "a 30% chance is better than a 0 one"): time left (the bonus
    -- timer, ~137 frames a tick) under this many frames per rivet still in: a move that might meet a fireball only after 8
    -- frames no longer counts as unsafe; progress decides
    local URG = params.riv_urgent and o.t and o.rivets_left and o.t * 137 < params.riv_urgent * o.rivets_left
    -- riv_hurry_bonus (Matt: "compare it as normal vs engaging only when 300 left on the bonus timer, regardless of rivets left"):
    -- the bonus timer (0x62B1, hundreds) at or under this: hurry (a move meeting a fireball only after 8 frames isn't unsafe);
    -- riv_hurry_pmax instead: a move with under this share of imagined futures touched isn't unsafe
    if params.riv_hurry_bonus and o.t and o.t <= params.riv_hurry_bonus and not params.riv_hurry_pmax then URG = true end
    -- riv_last_hurry (Matt, 2026-11-21: "a fireball jump is generally only if you're stuck in a non winnable scenario and the time
    -- is running out"; 129 of hp1's 1,278 deaths were the timer, nearly all with 5R left and him dithering on the right ladders):
    -- with only the last rivet left and the bonus at or under this (hundreds), hurry: commit to moves that meet a fireball only
    -- after 8 frames, so he gets onto its girder, where the jump over it finishes the board
    if params.riv_last_hurry and o.t and o.t <= params.riv_last_hurry and c.left_seen == 1 then URG = true end
    c.urgent = URG
    -- riv_risk_curve (Matt: "as timer gets lower and lower, risk % increases"): N frames per rivet still in is what he needs;
    -- with less than twice that left, a move counts as unsafe only if it could meet a fireball within U frames, U going from H
    -- (normal) down to 4 as the time left falls to nothing
    local RU
    if params.riv_risk_curve and o.t and o.rivets_left and o.rivets_left > 0 then
      local ratio = o.t * 137 / (params.riv_risk_curve * o.rivets_left)
      if ratio < 2 then RU = 4 + (H - 4) * ratio / 2; c.urgent = ratio < 0.5 or URG end
    end
    -- riv_risk_mc (Matt: "as timer gets lower and lower, risk % increases"; ignoring danger past 8 frames only swapped timer
    -- deaths for fireball deaths): N frames needed per rivet still in; with less than twice that left, a move whose share of
    -- imagined futures with a touch is under a limit counts as safe, the limit rising from 5% to 70% as the time left falls
    local PMAX
    if params.riv_hurry_pmax and params.riv_hurry_bonus and o.t and o.t <= params.riv_hurry_bonus then PMAX = params.riv_hurry_pmax end
    if params.riv_risk_mc and o.t and o.rivets_left and o.rivets_left > 0 then
      local ratio = o.t * 137 / (params.riv_risk_mc * o.rivets_left)
      if ratio < 2 then PMAX = 0.05 + 0.65 * (1 - ratio / 2) end
    end
    local S = params.riv_sticky
    local LC = params.riv_ladder_commit
    -- riv_expert (2026-12-01, the experts' recordings at level 5+, situation -> action): rules {g, zone, dist, side, ham, act, w}:
    -- on girder g, in that stretch (L/M/R), with the nearest fireball on his girder within dist px on that side (L/R), holding a
    -- hammer or not (nil: either), the safe option that moves the way the experts do ("left", "right", "toward", "away", "still")
    -- gets w added, so it beats standing still where they wouldn't stand
    local EXP
    if params.riv_expert and lad == 0 and FLOOR_Y[fl] and math.abs(y - FLOOR_Y[fl]) <= 3 then
      local near
      for _, fb in ipairs(fires) do
        if math.abs(fb.y - FLOOR_Y[fl]) < 12 and (not near or math.abs(fb.x - x) < math.abs(near)) then near = fb.x - x end
      end
      if near then
        local zone = x < 72 and "L" or x < 184 and "M" or "R"
        for _, r in ipairs(params.riv_expert) do
          if r.g == fl and r.zone == zone and math.abs(near) < r.dist and ((near < 0) and "L" or "R") == r.side and (r.ham == nil or (r.ham == (o.ham ~= 0))) then
            local act = r.act
            if act == "toward" then act = near < 0 and "left" or "right" elseif act == "away" then act = near < 0 and "right" or "left" end
            EXP = {act = act, w = r.w or 2}; c.expert_n = (c.expert_n or 0) + 1; break
          end
        end
      end
    end
    for _, o2 in ipairs(opts) do
      if EXP and not o2.hit and not o2.jump then
        local m = o2.m or 0
        local dir = ((m & 2) ~= 0) and "right" or ((m & 1) ~= 0) and "left" or (o2.name == "wait" and "still" or nil)
        if dir == EXP.act then o2.exp = true end
      end
      -- riv_jump_pmax (2026-11-21: 65% of his deaths are in the air; a jump commits him for 46 frames, and the worst-case check
      -- only sees where fireballs are now): a jump whose share of imagined futures with a touch is over this counts as unsafe
      -- (contact at 20 frames), so a safe ground move wins, and among unsafe moves it ranks low
      if params.riv_jump_pmax and o2.jump and o2.mc and o2.mc > params.riv_jump_pmax and not o2.hit then o2.hit = 20; o2.name = o2.name .. " (risky in the futures)" end
      local k = o2.hit and o2.hit or 1000 + o2.prog
      local wall = o2.pts and o2.pts.wall
      if URG and o2.hit and o2.hit >= 8 and not wall then k = 1000 + o2.prog - 8 / o2.hit end
      if RU and o2.hit and o2.hit >= RU and not wall then k = 1000 + o2.prog - RU / o2.hit end
      if PMAX and o2.hit and o2.mc and o2.mc <= PMAX and o2.hit >= 4 and not wall then k = 1000 + o2.prog - o2.mc end
      -- (the worst-case check also covers girder ends, gaps and Kong: anything it says is within riv_mc_near frames still counts)
      if params.riv_mc_only and o2.mc then k = (o2.hit and o2.hit <= (params.riv_mc_near or 8)) and o2.hit or 1000 * (1 - o2.mc) + o2.prog
      elseif params.riv_mc and o2.mc and not o2.hit then k = k - params.riv_mc * o2.mc end
      if o2.exp then k = k + EXP.w end
      if SW and o2.safe then k = k + (o2.hit and (params.riv_safe_hit or 8) or SW) * o2.safe / 60 end
      if params.riv_danger_w and not o2.hit and o2.pts then local dg = danger_at(o2.pts); if dg then k = k - params.riv_danger_w * dg end end
      -- riv_spawn_clock (Matt: "you always try and give it a good effort to get back before a respawn"; measured: a new fireball
      -- every 256 frames while there's room, the clock steady through a game, so learnt from the spawns he's seen)
      if params.riv_spawn_clock and not o2.hit and x < 128 and stay_right() and c.spawn_f and o2.pts then
        local due = 256 - ((f - c.spawn_f) % 256)
        for _, q in ipairs(o2.pts) do if q.x >= 128 and q.t <= due then k = k + params.riv_spawn_clock; break end end
      end
      if S and o2.name == c.last_opt then k = k + (o2.hit and S or 0.5) end
      -- on a ladder, keep climbing the way he's going unless the other end is clearly safer (LC frames of margin) or it's clear
      if LC and lad ~= 0 and c.climb_dir and o2.m == c.climb_dir then k = k + (o2.hit and LC or 3) end
      if not best or k > best.k then best = {k = k, o = o2} end
    end
    local o2 = best.o
    -- riv_lad_flee_up (option 2, learnt from 18,000 replays of ordinary moments: on a ladder with the nearest fireball close below
    -- him (within 32 px across) and coming his way, climbing on up beat his own play by ~9%, 66 moments; Matt: commit to the climb):
    -- climb on, unless that meets a fireball within 8 frames
    if params.riv_lad_flee_up and lad ~= 0 and o.ham == 0 then
      local near, nd
      for _, fb in ipairs(fires) do local dd = math.abs(fb.x - x) + math.abs(fb.y - y); if not nd or dd < nd then near, nd = fb, dd end end
      if near and near.y > y + 2 and math.abs(near.x - x) < 32 and ((near.x - x) * (near.vx or 0) < 0 or (near.vy or 0) < 0) then
        for _, q in ipairs(opts) do
          if q.m == UP and not (q.hit and q.hit <= 8) then o2 = q; break end
        end
      end
    end
    -- (riv_kong_wait) waiting by Kong with nothing threatening: straight jumps holding away from Kong (riv_kong_jump; points)
    if c.kw_at and params.riv_kong_jump and not o2.hit and jmp == 0 and f >= (c.kw_next or 0) then
      -- (a jump's direction is set at take-off: straight up, then held sideways in the air, which doesn't move him; JUMP | LEFT
      -- jumped him 21 px left onto 5L and through its gap)
      c.kw_next = f + 50; c.jump_until = f + 46; c.kw_air = f + 46; c.jump_kind = "jumping by Kong"; c.why = "jump by Kong"
      return JUMP
    end
    -- riv_plan2 (2026-11-17, from the play-outs of Matt's review 4: his deaths were usually escapable by a two-step plan found
    -- seconds before, e.g. "down, then left", "up, then jump left over the gap"): when his best move is waiting or could meet a
    -- fireball, he also weighs two-step plans (first step left / right / up / down for 20 or 45 frames, then left / right / up /
    -- down / still), each judged by the imagined futures over riv_plan2_t frames (never off a girder's end, into a gap or Kong; no
    -- contact in the first 8 frames by the worst-case check); a plan clearly safer than his move (by riv_plan2 in share of futures
    -- touched) is taken, its first step now, and re-planned every frame
    -- riv_plan2_always (2026-11-20, a general lever): the planner also weighs plans against an ordinary safe move, every 4th frame
    if params.riv_plan2 and lad == 0 and o.ham == 0 and MC and (o2.hit or o2.name == "wait" or (params.riv_plan2_always and f % 4 == 0)) then
      local T2 = params.riv_plan2_t or params.riv_mc_t or 90   -- (the same span as his own move's share)
      local function plan_course(steps)
        local pts, px, py, t, mode = {}, x, FLOOR_Y[fl], 0, nil
        for si, st in ipairs(steps) do
          local dur = (si == #steps) and (T2 - t) or st.n
          local cf = floor_of(py)
          local lcol
          if st.k == "up" or st.k == "down" then
            local lf = st.k == "up" and cf or cf - 1
            if lf < 1 or lf > 4 then return nil end
            for _, lx in ipairs(LADDERS[lf]) do if px >= lx and px <= lx + 7 then lcol = lx + 4 end end
            if not lcol then return nil end
          end
          local jstart
          for _ = 1, dur do
            t = t + 1
            if st.k == "jl" or st.k == "jr" then
              -- (riv_plan_gap) a jump across a pulled rivet's gap: 0.5 px a frame for 42 frames; he counts as at girder height
              -- (fireballs still reach him in the air)
              local d = st.k == "jl" and -1 or 1
              if jstart == nil then
                local g = floor_of(py)
                if math.abs(py - FLOOR_Y[g]) > 1 then return nil end
                local land = px + d * 21
                if land < ENDS[g][1] or land > ENDS[g][2] or not gap_between(g, px, land) then return nil end
                for _, r in ipairs(RIVETS) do if r[1] == g and c.gone[r[4]] and math.abs(land - (r[2] + r[3]) / 2) < 7 then return nil end end
                jstart = t
              end
              if t - jstart <= 42 then px = px + d * 0.5 end
            elseif st.k == "left" or st.k == "right" then
              local d = st.k == "left" and -1 or 1
              local nx = px + d * WALK
              local g = floor_of(py)
              if math.abs(py - FLOOR_Y[g]) <= 1 then
                if nx < ENDS[g][1] or nx > ENDS[g][2] or gap_between(g, px, nx) then return nil end
                if g == 5 and nx > KONG_L and nx < KONG_R then return nil end
                px = nx
              end
            elseif st.k == "up" or st.k == "down" then
              local target_y = st.k == "up" and FLOOR_Y[cf + 1] or FLOOR_Y[cf - 1]
              if st.k == "up" then py = math.max(target_y, py - CLIMB) else py = math.min(target_y, py + CLIMB) end
              px = lcol
            end
            if t % 4 == 0 then pts[#pts + 1] = {t = t, x = px, y = py} end
          end
        end
        return pts
      end
      local K = {left = LEFT, right = RIGHT, up = UP, down = DOWN, still = 0, jl = JUMP | LEFT, jr = JUMP | RIGHT}
      local K1 = params.riv_plan_gap and {"left", "right", "up", "down", "jl", "jr"} or {"left", "right", "up", "down"}
      local K2 = params.riv_plan_gap and {"left", "right", "up", "down", "still", "jl", "jr"} or {"left", "right", "up", "down", "still"}
      local DV = dv(DIFF)
      local function score(steps)
        local pts = plan_course(steps)
        if not pts or #pts <= 2 then return nil end
        local near = {}
        for _, q in ipairs(pts) do if q.t <= 8 then near[#near + 1] = q end end
        if contact(near) then return nil end
        local cr = {}
        for _, q in ipairs(pts) do cr[#cr + 1] = q.t; cr[#cr + 1] = q.x; cr[#cr + 1] = q.y end
        return dkh_native.rivsim(mc_fires, mc_gone, cr, {n = MCN(), T = T2, seed = f * 37 + 7, vr = DV[1], vl = DV[2], vd = DV[3], vu = DV[4] or 0.20, rx = params.riv_sim_rx, ry = params.riv_sim_ry, turn = params.riv_sim_turn, bias = params.riv_bias and 1 or 0, spawn_t = SPT})
      end
      -- riv_plan3 (Matt: "is it worth considering a 3 step planner as well?"): the riv_plan3 best two-step plans each get a
      -- third step, everything judged over riv_plan3_t frames (his own move too, over the same span)
      local P3 = params.riv_plan3
      if P3 then T2 = params.riv_plan3_t or 150 end
      local cand = {}
      for _, k1 in ipairs(K1) do
        for _, n1 in ipairs((k1 == "jl" or k1 == "jr") and {46} or {20, 45}) do
          for _, k2 in ipairs(K2) do
            local st = {{k = k1, n = n1}, {k = k2, n = 45}}
            local p = score({{k = k1, n = n1}, {k = k2}})
            if p then cand[#cand + 1] = {p = p, steps = st, name = string.format("%s %d, then %s", k1, n1, k2)} end
          end
        end
      end
      if P3 then
        table.sort(cand, function(a, b) return a.p < b.p end)
        local ext = {}
        for i = 1, math.min(P3, #cand) do
          for _, k3 in ipairs({"left", "right", "up", "down", "still"}) do
            local st = {cand[i].steps[1], cand[i].steps[2], {k = k3}}
            local p = score(st)
            if p then ext[#ext + 1] = {p = p, steps = st, name = cand[i].name .. ", then " .. k3} end
          end
        end
        for _, e in ipairs(ext) do cand[#cand + 1] = e end
      end
      local bestc
      for _, cd in ipairs(cand) do if not bestc or cd.p < bestc.p then bestc = cd end end
      -- his own move's share over the same span
      local own = o2.pts and o2.mc
      if P3 and o2.pts then
        local cr = {}
        for _, q in ipairs(o2.pts) do if not q.far then cr[#cr + 1] = q.t; cr[#cr + 1] = q.x; cr[#cr + 1] = q.y end end
        own = dkh_native.rivsim(mc_fires, mc_gone, cr, {n = MCN(), T = T2, seed = f * 37 + 7, vr = DV[1], vl = DV[2], vd = DV[3], vu = DV[4] or 0.20, rx = params.riv_sim_rx, ry = params.riv_sim_ry, turn = params.riv_sim_turn, bias = params.riv_bias and 1 or 0, spawn_t = SPT})
      end
      if bestc and (not own or bestc.p < own - params.riv_plan2) then
        local k1 = bestc.steps[1].k
        o2 = {name = "plan: " .. bestc.name, m = K[k1], prog = 0, jump = (k1 == "jl" or k1 == "jr") or nil}
      end
    end
    if o2.pull then c.pull = o2.pull end
    -- riv_ham_stuck (Matt, 2026-11-17: "I just watched a game fail because mario refused to pickup the hammer at the top to
    -- destroy the fireballs"; the skip, by the free pass or the first look, was decided once): stuck this many frames in a row
    -- (waiting, or every move could meet a fireball) with the middle hammer still there: it's back in his plan
    -- riv_2r_pressure (Matt, see the STAR loop): heading for 2R with his move blocked or unsafe, the hammer still on its stand, and
    -- at least this many fireballs in the approach to 2R (girder 2's right stretch, the ladders down to it, girder 3's right
    -- stretch) or on his own girder within 60 px: defer 2R (until the hammer's been taken and has run out, at most 900 frames)
    -- and take the hammer
    -- (2p1: with 2 fireballs and any blocked moment it fired in 15% of games and lost 47 / 83 where it fired: the hammer detour
    -- left 2R last and him dying late; riv_2r_pressure_wait: he must have been blocked this many frames in a row first)
    if target[4] == "2R" and (o2.hit or o2.name == "wait") then c.blocked2r = (c.blocked2r or 0) + 1 else c.blocked2r = 0 end
    if params.riv_2r_pressure and target[4] == "2R" and not c.defer_2r and o.ham == 0 and o.ham_mid == 1 and not c.ham_tried["HAM"] and (o2.hit or o2.name == "wait")
       and c.blocked2r >= (params.riv_2r_pressure_wait or 0) then
      local n = 0
      for _, fb in ipairs(fires) do
        local g2r = math.abs(fb.y - FLOOR_Y[2]) <= 6 and fb.x >= 184
        local g3r = math.abs(fb.y - FLOOR_Y[3]) <= 6 and fb.x >= 184
        local lad23 = fb.y > FLOOR_Y[3] + 4 and fb.y < FLOOR_Y[2] - 4 and fb.x >= 156
        local mine = FLOOR_Y[fl] and math.abs(fb.y - FLOOR_Y[fl]) <= 6 and math.abs(fb.x - x) <= 60
        if g2r or g3r or lad23 or mine then n = n + 1 end
      end
      if n >= params.riv_2r_pressure then c.defer_2r = f + 900; c.force_ham = true; c.free_right = nil; c.ham_skip = false; c.why = "pressured on the way to 2R: the hammer first"; c.defer_n = (c.defer_n or 0) + 1 end
    end
    if c.defer_2r and c.ham_tried["HAM"] and o.ham == 0 and f > c.defer_2r - 840 then c.defer_2r = nil end   -- (the hammer's been used: back to 2R)
    if params.riv_ham_stuck then
      if lad == 0 and (o2.hit or o2.name == "wait") then c.stuck = (c.stuck or 0) + 1 else c.stuck = 0 end
      if c.stuck >= params.riv_ham_stuck and o.ham_mid == 1 and not c.ham_tried["HAM"] and o.ham == 0 and not c.force_ham then
        c.force_ham = true; c.free_right = nil; c.ham_skip = false
      end
    end
    -- riv_wait_far (2026-11-22, the decision diff: in 10 of 27 escapable deaths he chose "wait" with no contact in sight and no
    -- imagined future touching him, while the move that lived was leaving the stretch by a ladder, "right, then up"; standing
    -- still, a longer look ahead is valid): when he'd wait because his route's next step is blocked, the futures of standing here
    -- over riv_wait_far_T (150) frames; if more than riv_wait_far of them touch him (0: whenever he'd wait), he heads for the far
    -- end of the nearest ladder on his stretch with nothing on it (an escape target for 180 frames; the route and the usual checks
    -- take him there)
    if params.riv_wait_far and lad == 0 and o.ham == 0 and not c.escape and o2.name == "wait" and MC and dkh_native and dkh_native.rivsim then
      local pw = params.riv_wait_far > 0 and futures(course("stand"), params.riv_wait_far_T or 150) or 1
      if pw > params.riv_wait_far then
        local best
        for _, cand in ipairs({{LADDERS[fl], fl + 1, UP}, {fl > 1 and LADDERS[fl - 1] or nil, fl - 1, DOWN}}) do
          if cand[1] and FLOOR_Y[cand[2]] then
            for _, lx in ipairs(cand[1]) do
              local lc = lx + 4
              if math.abs(lc - x) <= (params.riv_wait_far_reach or 60) and not gap_between(fl, x, lc) then
                local busy = false
                local ya, yb = math.min(FLOOR_Y[fl], FLOOR_Y[cand[2]]), math.max(FLOOR_Y[fl], FLOOR_Y[cand[2]])
                for _, fb in ipairs(fires) do
                  if math.abs(fb.x - lc) <= 8 and fb.y >= ya - 4 and fb.y <= yb + 4 then busy = true end   -- on the ladder or at either end
                end
                if not busy and (not best or math.abs(lc - x) < best.d) then best = {fl = cand[2], x = lc, d = math.abs(lc - x)} end
              end
            end
          end
        end
        if best then c.escape = {fl = best.fl, x = best.x, till = f + 180}; c.why = "leaving by the ladder: waiting here looks bad"; c.wait_far_n = (c.wait_far_n or 0) + 1 end
      end
    end
    -- SCENLOG (2026-11-26, the survivor-inclusive drill): "girder:xlo:xhi:target[:blocked]"; every moment (60 frames apart) that
    -- matches is logged, from survivors and deaths alike, so a destination can be valued on all of them, not on the deaths only
    if SCENF and lad == 0 and (not c.slog_f or f - c.slog_f >= 60) then
      local sg, slo, shi, stg, sbl = SCENSPEC[1], SCENSPEC[2], SCENSPEC[3], SCENSPEC[4], SCENSPEC[5]
      if fl == sg and x >= slo and x <= shi and (stg == "any" or target[4] == stg) and (not sbl or o2.hit or o2.name == "wait") then
        c.slog_f = f; SCENF:write(string.format("%d %d %s %s\n", c.game_id or 0, f, o2.name:gsub(" ", "_"), tostring(o2.hit)))
      end
    end
    -- DANGERLOG (2026-11-23, the danger-moment table): the frames where his best move could meet a fireball within 48 frames, or he
    -- waits with his route blocked: the moments to replay with every move, survivors included (the last-second table was built from
    -- deaths only and misled)
    if DANGERF and lad == 0 and ((o2.hit and o2.hit <= 48) or (o2.name == "wait" and s and s.kind ~= "walk")) and (not c.dlog_f or f - c.dlog_f >= 60) then
      c.dlog_f = f; DANGERF:write(string.format("%d %d %s %s\n", c.game_id or 0, f, o2.name:gsub(" ", "_"), tostring(o2.hit)))
    end
    -- OPTSAT=frame (the decision diff, 2026-11-22): his whole option list, with each one's first contact and share of imagined
    -- futures touched, and his choice, on the frames from that one to 6 later
    local oat = tonumber(os.getenv("OPTSAT") or "")
    if oat and f >= oat and f <= oat + 6 then
      local t = {}
      for _, q in ipairs(opts) do t[#t + 1] = string.format("%s [hit %s, mc %s]", q.name, tostring(q.hit), q.mc and string.format("%.2f", q.mc) or "-") end
      io.stderr:write(string.format("OPTSAT f=%d x=%d y=%d lad=%d target=%s chose=%s | %s\n", f, x, y, lad, tostring(target[4]), o2.name, table.concat(t, "; ")))
    end
    if os.getenv("RIVOPTS") and o2.name == "wait" then
      local t = {}
      for _, q in ipairs(opts) do t[#t + 1] = q.name .. "=" .. tostring(q.hit) end
      io.stderr:write("OPTS f=", f, " x=", x, " fl=", fl, " step=", tostring(s.kind), "/", tostring(s.x), " target=", target[4], " | ", table.concat(t, ", "), "\n")
    end
    -- the safety map: every option could meet a fireball soon: head for the spot on the board with the most time to spare
    -- (his time to get there by his routes, gap jumps at any distance included, against the soonest a fireball could)
    local ESC = params.riv_escape
    if ESC and o2.hit and o2.hit <= ESC and not c.escape and o.ham == 0 then
      local spots = {}
      for sf = 1, 5 do
        local a, b = ENDS[sf][1] + 4, ENDS[sf][2] - 4
        local xs = {(a + 72) // 2, 128, (183 + b) // 2}
        for lf = math.max(1, sf - 1), math.min(4, sf) do for _, lx in ipairs(LADDERS[lf]) do xs[#xs + 1] = lx + 4 end end
        for _, sx in ipairs(xs) do
          local inriv = false
          for _, r in ipairs(RIVETS) do if r[1] == sf and sx >= r[2] - 3 and sx <= r[3] + 3 then inriv = true end end
          if not inriv and sx >= a and sx <= b then spots[#spots + 1] = {sf, sx} end
        end
      end
      local bestm, bspot
      for _, sp in ipairs(spots) do
        local st = route(fl, x, sp[1], sp[2], {sp[1], sp[2], sp[2], "SAFE"}, false)
        if st then
          local tm = steps_time(st, x)
          local tfb = math.huge
          for _, fb in ipairs(fires) do tfb = math.min(tfb, fb_time(fb, sp[1], sp[2], VR, VL, VD, VU)) end
          local m = tfb - tm
          if params.riv_escape_near then
            -- the nearest spot that's safe by the margin (a human goes to the closest safe place, not the far corner)
            if m > (params.riv_escape_margin or 20) and (not bspot or tm < bspot.tm) then bestm, bspot = m, {sp[1], sp[2], tm = tm} end
          elseif not bestm or m > bestm then bestm, bspot = m, sp end
        end
      end
      if bspot and bestm > (params.riv_escape_margin or 20) and not (bspot[1] == fl and math.abs(bspot[2] - x) <= 2) then
        c.escape = {fl = bspot[1], x = bspot[2], till = f + 180}
      end
    end
    -- riv_strat (2026-12-02, the strategic layer; Matt: "It needs to be 97%"; the tactical oracles' ceiling was 38% of level-5
    -- deaths, the rest decided 5-20 s earlier): every riv_strat_every frames his own player plays the next riv_strat_h frames on
    -- copies of the machine with the dice re-rolled (riv_strat_n each), as he is and under each applicable directive: take a
    -- hammer now, hunt with the hammer he holds, hold girder 3's or 2's middle, another rivet first. A copy scores 0 if he dies,
    -- else 1 + riv_strat_w_gone per rivet pulled in it (a cleared board: all that were left); the best directive is followed for
    -- its duration when it beats his own play by riv_strat_margin (per die). Human-limited as the rollout: dice re-rolled, not read.
    if params.riv_strat and not ROLLING and manager and manager.machine and f >= (params.riv_strat_from or 300) then
      local mac = manager.machine
      if c.strat_asked then
        local res = mac:peek_live_result()
        if res then
          local A = c.strat_asked; c.strat_asked = nil; c.strat_live = nil
          local P = c.strat_prog or {}
          if A.phase == 1 then
            -- (two-phase, like the rollout's: his own play alone first; if every die lived there is nothing to choose, otherwise
            -- the alternatives and his own play again with riv_strat_n2 dice each)
            local lived = 0
            for _, r in ipairs(res) do if r[2] == 2 or r[2] == 0 or r[1] >= A.h - 1 then lived = lived + 1 end end
            c.strat_asks = (c.strat_asks or 0) + 1
            if lived >= A.n then
              c.strat_log = c.strat_log or {}
              if #c.strat_log < 300 then c.strat_log[#c.strat_log + 1] = string.format("%d:own_ok", A.f) end
            else
              local cands = {A.cands[1]}; for _, cd in ipairs(A.alts) do cands[#cands + 1] = cd end
              c.strat_prog = {}
              c.strat_live = {cands = cands, n = params.riv_strat_n2 or 8, h = A.h, f = A.f, gone0 = A.gone0, live = true, phase = 2}
              mac:peek_live(#cands, c.strat_live.n, (f * 7919 + (c.game_id or 0) * 131 + 1979) % 2147483647 + 1, A.h)
              c.strat_asked = c.strat_live
              if os.getenv("STRATDBG") then io.stderr:write(string.format("STRAT phase 2 f=%d own lived %d of %d\n", f, lived, A.n)) end
            end
            goto strat_done
          end
          for i, r in ipairs(res) do
            local cd = A.cands[(i - 1) // A.n + 1]
            if cd then
              local sc = 0
              if r[2] == 2 then sc = 1 + params.riv_strat_w_gone * (8 - A.gone0)
              elseif r[2] == 0 or r[1] >= A.h - 1 then sc = 1 + params.riv_strat_w_gone * math.max(0, ((P[i] and P[i].gone) or A.gone0) - A.gone0) end
              cd.score = (cd.score or 0) + sc
            end
          end
          local own, best = A.cands[1], nil
          for i = 2, #A.cands do local cd = A.cands[i]; if not best or (cd.score or 0) > (best.score or 0) then best = cd end end
          local parts = {}; for _, cd in ipairs(A.cands) do parts[#parts + 1] = string.format("%s=%.2f", cd.name, (cd.score or 0) / A.n) end
          local chosen = "own"
          if best and (best.score or 0) - (own.score or 0) >= params.riv_strat_margin * A.n then
            c.directive = best.directive; c.directive.till = f + (best.directive.dur or 600)
            if best.directive.kind == "hold" then c.escape = {fl = best.directive.fl, x = best.directive.x, till = c.directive.till, hold = true} end
            c.strat_n = (c.strat_n or 0) + 1; chosen = best.name; c.why = "strategy: " .. best.name
          end
          c.strat_log = c.strat_log or {}
          if #c.strat_log < 300 then c.strat_log[#c.strat_log + 1] = string.format("%d:%s:%s", A.f, chosen, table.concat(parts, ",")) end
          if os.getenv("STRATDBG") then io.stderr:write(string.format("STRAT f=%d asked=%d chosen=%s %s\n", f, A.f, chosen, table.concat(parts, " "))) end
        end
      elseif not c.roll_asked and (not c.strat_last or f - c.strat_last >= (params.riv_strat_every or 300)) and lad == 0 and (o.jmp or 0) == 0 then
        local cands = {{name = "own"}}
        local dur = params.riv_strat_dur or 600
        if o.ham == 0 then
          for _, hn in ipairs({"HAM", "LHAM"}) do
            local h = HAMS[hn]
            if o[h.avail] ~= 0 and not c.ham_tried[hn] and not (target and target[4] == hn) then cands[#cands + 1] = {name = "hammer " .. hn, directive = {kind = "hammer", name = hn, dur = dur}} end
          end
        elseif not params.riv_hunt then
          cands[#cands + 1] = {name = "hunt", directive = {kind = "hunt", dur = dur}}
        end
        for _, hg in ipairs(params.riv_strat_holds or {3, 2}) do
          if not (fl == hg and math.abs(x - 128) < 24) then cands[#cands + 1] = {name = "hold " .. hg, directive = {kind = "hold", fl = hg, x = 128, dur = params.riv_strat_hold or 300}} end
        end
        if params.riv_strat_next ~= false and target and not HAMS[target[4]] then
          for _, n in ipairs(params.riv_order or (params.riv_5r_first and STAR5 or STAR)) do
            if not HAMS[n] and not c.gone[n] and n ~= target[4] then cands[#cands + 1] = {name = "next " .. n, directive = {kind = "next", name = n, dur = dur}}; break end
          end
        end
        if #cands > 1 then
          local gone0 = 0; for _ in pairs(c.gone) do gone0 = gone0 + 1 end
          c.strat_prog = {}
          local alts = {}; for i = 2, #cands do alts[#alts + 1] = cands[i] end
          c.strat_live = {cands = {cands[1]}, alts = alts, n = params.riv_strat_n or 4, h = params.riv_strat_h or 720, f = f, gone0 = gone0, live = true, phase = 1}
          mac:peek_live(1, c.strat_live.n, (f * 7919 + (c.game_id or 0) * 131 + 977) % 2147483647 + 1, c.strat_live.h)
          c.strat_asked = c.strat_live
          if os.getenv("STRATDBG") then local t = {}; for _, cd in ipairs(cands) do t[#t + 1] = cd.name end; io.stderr:write(string.format("STRAT ASK f=%d n=%d h=%d: %s\n", f, c.strat_live.n, c.strat_live.h, table.concat(t, " | "))) end
        end
        c.strat_last = f
      end
      ::strat_done::
    end
    -- riv_roll (2026-11-26, Matt: "can we employ 'not knowing but choosing perfectly' in real time?"): the real engine on re-rolled
    -- dice, from a copy of the machine (peek_seqs with a seed): his own press and each raw move (left, right, up, down, jump left,
    -- jump right), each held 45 frames then nothing, riv_roll_n dice, riv_roll_h frames; asked every riv_roll_every frames while a
    -- fireball is near; the answer comes next frame: a move whose survival beats his own press's by riv_roll (the margin) is taken
    -- for 45 frames. Offline proxy (runs/rollout_proxy.txt): fired at 21% of the value map's weak moments, +34 points each, 0 of
    -- 300 safe. Human-limited note: the dice are re-rolled, not read; the copy does hold the fireballs' true positions, not his
    -- few-frames-late view.
    if params.riv_roll and not ROLLING and manager and manager.machine and c.gone["3L"] and not c.strat_asked then
      local mac = manager.machine
      local function rawb(m) return string.char((((m & 2) ~= 0) and 1 or 0) | (((m & 1) ~= 0) and 2 or 0) | (m & 0x1C)) end
      if c.roll_asked then
        local res = c.roll_asked.live and mac:peek_live_result() or mac:peek_seqs_result()
        if os.getenv("ROLLDBG") and f <= c.roll_asked.f + 3 then io.stderr:write(string.format("READ f=%d live=%s res=%s\n", f, tostring(c.roll_asked.live), tostring(res))) end
        if res then
          local A = c.roll_asked; c.roll_asked = nil
          if os.getenv("ROLLDBG") then local t = {}; for i, r in ipairs(res) do t[#t + 1] = r[1] .. "/" .. r[2] end; io.stderr:write(string.format("RES f=%d asked=%d copies=%d: %s\n", f, A.f, #res, table.concat(t, " "))) end
          for i, r in ipairs(res) do
            local cd = A.cands[(i - 1) // A.n + 1]
            if cd then cd.lived = (cd.lived or 0) + ((r[2] == 2 or r[1] >= A.h - 1) and 1 or 0) end
          end
          -- riv_roll_twophase (2026-11-28, Matt: "you are definitely going to need to reduce the time these tests take"): his own
          -- copies first; the alternatives are only played when his own result leaves room for one to be riv_roll ahead
          -- (own lived >= n - margin*n: nothing can beat it by the margin, the ask ends here; no decision changes, one frame later)
          if A.phase == 1 then
            local ol = A.cands[1].lived or 0
            c.roll_asks = (c.roll_asks or 0) + 1
            if A.n - ol < params.riv_roll * A.n or (lad ~= 0 and not params.riv_roll_ladders) or (o.ham ~= 0 and not params.riv_roll_hammer) then
              c.ask_log = c.ask_log or {}; if #c.ask_log < 400 then c.ask_log[#c.ask_log + 1] = string.format("%d:%d:-:own_ok:%d:%d", f, ol, math.floor((A.minmc or 0) * 100), A.hit and 1 or 0) end
              c.roll_skipped = (c.roll_skipped or 0) + 1
            else
              local alts = A.alts
              c.roll_live = {cands = alts, n = A.n, h = A.h, f = f, live = true, phase = 2, own_lived = ol, minmc = A.minmc, hit = A.hit}
              mac:peek_live(#alts, A.n, (f * 7919 + (c.game_id or 0) * 131 + 17) % 2147483647 + 1, A.h)
              c.roll_asked = c.roll_live
            end
            goto roll_done
          end
          local own, best = {lived = A.own_lived or 0}, nil
          local function landing_ok(m)
            if (m & 16) == 0 then return true end
            local dir = (m & 2) ~= 0 and 1 or -1; local land = x + dir * 21
            if not (fl and ENDS[fl]) then return false end
            if land <= ENDS[fl][1] or land >= ENDS[fl][2] or gap_between(fl, x, land) then return false end
            if fl == 5 and params.riv_kong ~= false and land > KONG_L - 6 and land < KONG_R + 6 then return false end
            return true
          end
          for _, cd in ipairs(A.cands) do
            if cd.own then own.lived = math.max(own.lived, cd.lived or 0)
            elseif landing_ok(cd.m) and (not best or (cd.lived or 0) > best.lived) then best = cd; best.lived = cd.lived or 0 end
          end
          if not A.phase then c.roll_asks = (c.roll_asks or 0) + 1 end
          c.ask_log = c.ask_log or {}; if #c.ask_log < 400 then c.ask_log[#c.ask_log + 1] = string.format("%d:%d:%d:%s:%d:%d", f, own.lived, best and best.lived or -1, best and best.name:gsub(" ", "_") or "-", math.floor((A.minmc or 0) * 100), A.hit and 1 or 0) end   -- (every ask: frame, own's best, the best alternative, his futures' cleanest option (contact share x100), his choice had a contact)
          -- (riv_roll_min: the move must itself live this share; riv_roll_gap: one move, then his own play for this long, no chain)
          if best and f == A.f + 1 and (lad == 0 or params.riv_roll_ladders) and (o.ham == 0 or params.riv_roll_hammer) and (best.lived - (own.lived or 0)) / A.n >= params.riv_roll and best.lived / A.n >= (params.riv_roll_min or 0.5) then
            c.roll_last = f + (params.riv_roll_gap or 120)
            c.roll_n = (c.roll_n or 0) + 1
            c.roll_force = {m = best.m, f0 = f, till = f + ((best.m & 16) ~= 0 and 46 or 45), name = best.name, force = best.force}
            c.roll_log = c.roll_log or {}; c.roll_log[#c.roll_log + 1] = string.format("%d:%s:%d/%d", f, best.name:gsub(" ", "_"), own.lived or 0, best.lived)
            if (best.m & 16) ~= 0 then c.jump_until = f + 46; c.jump_kind = "rollout " .. best.name; c.jumps = c.jumps or {}; c.jumps["rollout"] = (c.jumps["rollout"] or 0) + 1 end
          end
          ::roll_done::
        end
      end
      if c.roll_force then
        if f <= c.roll_force.till then
          local rf = c.roll_force; c.why = "the dice-blind rollout: " .. rf.name
          if rf.force and #rf.force > 1 then
            -- (a two-step plan: the step this frame falls in; a jump step is pressed 3 frames then released)
            local t, from = f - rf.f0, rf.f0
            local mstep = 0
            for _, q in ipairs(rf.force) do if t < q.n then mstep = q.inp; break end; t = t - q.n; from = from + q.n end
            if (mstep & 16) ~= 0 then return (f < from + 3) and mstep or 0 end
            local dir = (mstep & 2) ~= 0 and 1 or ((mstep & 1) ~= 0 and -1 or 0)
            if dir ~= 0 and fl and ENDS[fl] and ((dir < 0 and x <= ENDS[fl][1] + 4) or (dir > 0 and x >= ENDS[fl][2] - 4) or gap_between(fl, x, x + dir * 8)) then c.roll_force = nil; c.roll_stopped = (c.roll_stopped or 0) + 1
            else return mstep end
          elseif (rf.m & 16) ~= 0 then return (f < rf.f0 + 3) and rf.m or 0 end
          -- (roll5: 45 falls in 829 fired games: a forced walk off a girder end or into a gap. The end / gap stops it; his play resumes)
          local dir = (rf.m & 2) ~= 0 and 1 or ((rf.m & 1) ~= 0 and -1 or 0)
          if dir ~= 0 and fl and ENDS[fl] and ((dir < 0 and x <= ENDS[fl][1] + 4) or (dir > 0 and x >= ENDS[fl][2] - 4) or gap_between(fl, x, x + dir * 8)) then c.roll_force = nil; c.roll_stopped = (c.roll_stopped or 0) + 1
          else return rf.m end
        else c.roll_force = nil end
      end
      -- his own play in the copy: his route to the current target as presses (walk, climb, jump steps), not his press then standing
      -- still (the first version's baseline died far more than his real play, and the rule fired at nearly every ask)
      local function route_inputs(h)
        local q, px, py, pf = {}, x, y, floor_of(y)
        local save_cross = c.cross
        local st = route(pf, px, target[1], (target[2] + target[3]) // 2, target, o.ham ~= 0)
        c.cross = save_cross
        if not st then return nil end
        local function push(m, k) for _ = 1, k do if #q < h then q[#q + 1] = m end end end
        for _, sp in ipairs(st) do
          if sp.kind == "walk" then push(sp.x > px and 2 or 1, math.ceil(math.abs(sp.x - px) / WALK)); px = sp.x
          elseif sp.kind == "jump" then push(16 | (sp.d > 0 and 2 or 1), 3); push(0, 43); px = px + sp.d * 21
          else local ty = FLOOR_Y[sp.fl]; push(ty < py and 4 or 8, math.ceil(math.abs(ty - py) / 0.4)); py, pf = ty, sp.fl; px = sp.x end
          if #q >= h then break end
        end
        push(0, h)
        return q
      end
      if not c.roll_asked and (lad == 0 or params.riv_roll_ladders) and (o.ham == 0 or params.riv_roll_hammer) and f >= (c.roll_from or 0) and (not c.roll_last or f - c.roll_last >= (params.riv_roll_every or 8)) then
        local near = false
        for _, fb in ipairs(fires) do if math.abs(fb.x - x) <= (params.riv_roll_near or 64) and math.abs(fb.y - y) <= (params.riv_roll_dy or 48) then near = true; break end end
        -- riv_roll_gate (v4): ask only when his own imagined futures see some danger (the cleanest option's contact share at least
        -- this; the option dumps: weak moments 0.18 on average, safe 0.01; the ask logs: safe fires 6.5% -> 0.6% of asks, weak 13% -> 3.4%)
        local minmc0
        for _, q in ipairs(opts) do if q.mc and (not minmc0 or q.mc < minmc0) then minmc0 = q.mc end end
        if near and (minmc0 or 0) < (params.riv_roll_gate or 0) then near = false end
        if os.getenv("ROLLDBG") and f % 30 == 0 then io.stderr:write(string.format("ROLL f=%d near=%s minmc=%s gate=%s live=%s asked=%s last=%s\n", f, tostring(near), tostring(minmc0), tostring(params.riv_roll_gate), tostring(params.riv_roll_live), tostring(c.roll_asked ~= nil), tostring(c.roll_last))) end
        if near then
          local n, h = params.riv_roll_n or 8, params.riv_roll_h or 120
          local m0 = o2.m or 0
          if params.riv_roll_sham then
            -- (isolating roll5's +107 in asked-but-not-fired games: the copies consume his random stream; this consumes as much and does nothing else)
            for _ = 1, params.riv_roll_sham do math.random() end
            c.roll_asks = (c.roll_asks or 0) + 1; c.roll_last = f
          elseif params.riv_roll_live then
            -- the live rollout (riv_roll_live): his own player plays every future on the copy (agent.lua ROLL_*); the alternatives
            -- are him with one forced move first
            local cands = {{name = "own", own = true, m = m0}}
            -- (riv_roll_prune: no up without a ladder foot within reach, no down without a ladder top, no walk or jump into a
            -- girder end or a gap; roughly 7 -> 4-5 candidates)
            local function useful(m)
              if not params.riv_roll_prune then return true end
              -- (riv_roll_ladder_check: a forced climb only onto a ladder his own check calls clear: no fireball within 8 px of it
              -- between the two girders; roll8's extra "falls" were deaths on ladders a forced up/down committed him to)
              local function ladder_clear(lx, fa, fb_)
                if not params.riv_roll_ladder_check then return true end
                local ya, yb = math.min(FLOOR_Y[fa], FLOOR_Y[fb_]), math.max(FLOOR_Y[fa], FLOOR_Y[fb_])
                for _, fb in ipairs(fires) do if math.abs(fb.x - lx) <= 8 and fb.y >= ya - 4 and fb.y <= yb + 4 then return false end end
                return true
              end
              if m == 4 then for _, lx in ipairs(LADDERS[fl] or {}) do if math.abs(lx - x) <= 24 and FLOOR_Y[fl + 1] and ladder_clear(lx, fl, fl + 1) then return true end end; return false end
              if m == 8 then for _, lx in ipairs(LADDERS[fl - 1] or {}) do if math.abs(lx - x) <= 24 and FLOOR_Y[fl - 1] and ladder_clear(lx, fl, fl - 1) then return true end end; return false end
              local dir = (m & 2) ~= 0 and 1 or -1; local reach = (m & 16) ~= 0 and 21 or 24
              if not ENDS[fl] then return true end
              if (dir < 0 and x - reach <= ENDS[fl][1]) or (dir > 0 and x + reach >= ENDS[fl][2]) then return false end
              if gap_between(fl, x, x + dir * reach) then return false end
              return true
            end
            -- (riv_roll_ladders: on a ladder the alternatives are up and down only: carry on or go back; the weak-moment table was
            -- full of ladder deaths, "climb on up" / "back down")
            -- (riv_roll_hammer: holding the hammer he can only walk, so the alternatives are left and right)
            local alts_list = (lad ~= 0) and {{"up", 4}, {"down", 8}} or (o.ham ~= 0) and {{"left", 1}, {"right", 2}} or {{"left", 1}, {"right", 2}, {"up", 4}, {"down", 8}, {"jump left", 17}, {"jump right", 18}}
            for _, al in ipairs(alts_list) do
              if lad ~= 0 or useful(al[2]) then
                local nn = (al[2] & 16) ~= 0 and 46 or 45
                cands[#cands + 1] = {name = al[1], m = al[2], force = {{inp = al[2], n = nn}}, n = nn}
              end
            end
            -- riv_roll_twostep (2026-11-30): two-step plans as candidates too: a walk of 24 frames toward a ladder, then the climb
            -- (left/right then up/down); the first move is pruned like a single one
            if params.riv_roll_twostep and lad == 0 and o.ham == 0 then
              for _, ts in ipairs({{"left then up", 1, 4}, {"right then up", 2, 4}, {"left then down", 1, 8}, {"right then down", 2, 8}}) do
                if useful(ts[2]) then cands[#cands + 1] = {name = ts[1], m = ts[2], force = {{inp = ts[2], n = 24}, {inp = ts[3], n = 21}}, n = 45} end
              end
            end
            c.roll_cands = (c.roll_cands or 0) + #cands - 1
            local mm
            for _, q in ipairs(opts) do if q.mc and (not mm or q.mc < mm) then mm = q.mc end end
            if params.riv_roll_twophase then
              local alts = {}
              for i = 2, #cands do alts[#alts + 1] = cands[i] end
              c.roll_live = {cands = {cands[1]}, alts = alts, n = n, h = h, f = f, live = true, phase = 1, minmc = mm, hit = o2.hit ~= nil}
              mac:peek_live(1, n, (f * 7919 + (c.game_id or 0) * 131) % 2147483647 + 1, h)
            else
              c.roll_live = {cands = cands, n = n, h = h, f = f, live = true, minmc = mm, hit = o2.hit ~= nil}
              mac:peek_live(#cands, n, (f * 7919 + (c.game_id or 0) * 131) % 2147483647 + 1, h)
            end
            c.roll_asked = c.roll_live; c.roll_last = f
            if os.getenv("ROLLDBG") then io.stderr:write(string.format("ASK f=%d live n=%d h=%d\n", f, n, h)) end
          else
          local first = rawb(m0)
          local function walk(m) return first .. rawb(m):rep(45) .. rawb(0):rep(h - 46) end
          local function jump(m) return first .. rawb(m):rep(3) .. rawb(0):rep(h - 4) end
          -- his own play as several plausible continuations, the best of them counting (v2: a single route-as-presses baseline
          -- died far more than his real play, and the rule fired in 27% of safe replays): his route now; still 24 frames then the
          -- route; his press 20 frames then the route; his press 45 frames then still
          local plan = route_inputs(h)
          local function seqfrom(k, mh) local t = {first}; for i = 1, h - 1 do t[#t + 1] = rawb(i <= k and mh or (plan[i - k] or 0)) end; return table.concat(t) end
          local cands = {}
          if plan then
            cands[#cands + 1] = {name = "own route", own = true, m = m0, s = seqfrom(0, 0)}
            cands[#cands + 1] = {name = "own wait", own = true, m = m0, s = seqfrom(24, 0)}
            cands[#cands + 1] = {name = "own press", own = true, m = m0, s = seqfrom(20, m0)}
            -- (v4: longer waits and a back-off away from the nearest fireball, which his real closed-loop play does)
            cands[#cands + 1] = {name = "own wait 48", own = true, m = m0, s = seqfrom(48, 0)}
            cands[#cands + 1] = {name = "own wait 72", own = true, m = m0, s = seqfrom(72, 0)}
            local nf
            for _, fb in ipairs(fires) do if not nf or math.abs(fb.x - x) < math.abs(nf.x - x) then nf = fb end end
            if nf then cands[#cands + 1] = {name = "own back off", own = true, m = m0, s = seqfrom(20, (nf.x > x) and 1 or 2)} end
          end
          cands[#cands + 1] = {name = "own", own = true, m = m0, s = ((m0 & 16) ~= 0) and jump(m0) or walk(m0)}
          local alts = {
            {name = "left", m = 1, s = walk(1)}, {name = "right", m = 2, s = walk(2)}, {name = "up", m = 4, s = walk(4)}, {name = "down", m = 8, s = walk(8)},
            {name = "jump left", m = 17, s = jump(17)}, {name = "jump right", m = 18, s = jump(18)}}
          for _, cd in ipairs(alts) do cands[#cands + 1] = cd end
          local strs = {}
          for _, cd in ipairs(cands) do for _ = 1, n do strs[#strs + 1] = cd.s end end
          mac:peek_seqs(strs, (f * 7919 + (c.game_id or 0) * 131) % 2147483647 + 1)
          local minmc
          for _, q in ipairs(opts) do if q.mc and (not minmc or q.mc < minmc) then minmc = q.mc end end
          c.roll_asked = {cands = cands, n = n, h = h, f = f, minmc = minmc, hit = o2.hit ~= nil}; c.roll_last = f
          end
        end
      end
    end
    -- riv_nohope (2026-11-26, the value map's weak moments read back through his own numbers: at 47 of 265 moments where a simple
    -- move was 30+ points better than his play, every option on offer was touched in 40%+ of his imagined futures, and at none of
    -- 288 safe moments; he waited at 18 of them and died; the winning move was a jump over the nearest fireball in 15, away in 6):
    -- with no clean option, a fireball at his height within riv_nohope_dist is life or death now: jump it
    if params.riv_nohope and lad == 0 and o.ham == 0 and c.gone["3L"] and not params.riv_no_fire_jump and not (c.nohope_till and c.nohope_till > f) then
      local minmc
      for _, q in ipairs(opts) do if q.mc and (not minmc or q.mc < minmc) then minmc = q.mc end end
      if minmc and minmc >= params.riv_nohope then
        local nf, nd
        for _, fb in ipairs(fires) do
          local d = math.abs(fb.x - x)
          if math.abs(fb.y - FLOOR_Y[fl]) < (params.riv_lod_dy or 12) and (not nd or d < nd) then nf = fb; nd = d end
        end
        if nf and nd >= 4 and nd < (params.riv_nohope_dist or 48) then
          c.nohope_n = (c.nohope_n or 0) + 1; c.nohope_till = f + (params.riv_nohope_gap or 240)   -- (one jump, then his own play: a chain of them lost)
          c.jump_until = f + 44; c.why = "no clean option: jump the fireball"; c.jump_kind = "no hope"; c.jumps = c.jumps or {}; c.jumps["no hope"] = (c.jumps["no hope"] or 0) + 1
          local dir = (nf.x > x) and 1 or -1   -- over it (the oracle's jumps: over the nearest 15, away 6)
          if params.riv_nohope_dir == "away" then dir = -dir end
          local land = x + dir * 21
          if fl == 5 and params.riv_kong ~= false and land > KONG_L - 6 and land < KONG_R + 6 then
            dir = -dir; land = x + dir * 21
            if land > KONG_L - 6 and land < KONG_R + 6 then dir = 0; land = x end
          end
          local side = (dir ~= 0 and land > ENDS[fl][1] and land < ENDS[fl][2] and not gap_between(fl, x, land)) and (dir > 0 and RIGHT or LEFT) or 0
          return JUMP | side
        end
      end
    end
    -- life or death: contact within a few frames whatever he does, a fireball on his girder this close: jump
    -- (the second computer review: a jump is a real answer in 9 of its 10 groups) riv_fire_jump_at: how soon contact has to be,
    -- whatever he does, before he jumps (4 frames: maybe too late for the jump to clear)
    if o2.hit and o2.hit <= (params.riv_fire_jump_at or 4) and lad == 0 and not params.riv_no_fire_jump then
      for _, fb in ipairs(fires) do
        -- riv_lod_dy (Matt's review 4, #8: "why did he try to straight jump a fireball that was coming up under him?"): only a
        -- fireball this close to his girder's height counts (12: one on the ladder below did)
        -- riv_fire_jump_dist (2026-11-23, the last-second table, 200 deaths replayed with every move on new dice: with the nearest
        -- fireball on one side of him on his girder, a jump away a second before contact lived ~60% against his own play's
        -- 17-34%; his own jump, at 4 frames to contact, survives 20%): the fireball can be this far off when he jumps early
        if math.abs(fb.y - FLOOR_Y[fl]) < (params.riv_lod_dy or 12) and math.abs(fb.x - x) < (params.riv_fire_jump_dist or (JUMP_AT + 6)) then
          c.jump_until = f + 44; c.why = "jump the fireball"; c.jump_kind = "jumping a fireball"; c.jumps = c.jumps or {}; c.jumps["jump the fireball"] = (c.jumps["jump the fireball"] or 0) + 1
          -- which way: riv_jump_dir "toward" (over it: it passes underneath), "straight", or "away" (the first version)
          local jd = params.riv_jump_dir or "away"   -- (measured: away 207 / 500, toward 186, straight 188)
          local dir = (jd == "straight") and 0 or ((jd == "toward") == (fb.x > x) and 1 or -1)
          local land = x + dir * 21
          -- (falls, 2026-11-24: on the top girder a life-or-death jump landing in Kong's reach killed him 6 times in 30,000: then the
          -- other way, or straight if that's blocked too)
          if fl == 5 and params.riv_kong ~= false and land > KONG_L - 6 and land < KONG_R + 6 then
            dir = -dir; land = x + dir * 21
            if land > KONG_L - 6 and land < KONG_R + 6 then dir = 0; land = x end
          end
          local side = (dir ~= 0 and land > ENDS[fl][1] and land < ENDS[fl][2] and not gap_between(fl, x, land)) and (dir > 0 and RIGHT or LEFT) or 0
          return JUMP | side
        end
      end
    end
    if o2.jump then c.jump_until = f + 46; c.jump_kind = o2.name; c.jumps = c.jumps or {}; local jk = o2.name:gsub(" to .*", ""):gsub(" %(.*", ""); c.jumps[jk] = (c.jumps[jk] or 0) + 1 end
    -- riv_reroute (2026-11-23, three decision-diff rounds: his choice at the moment a robust escape existed was "wait" in 10 / 27,
    -- 5 / 28 and 8 / 21 deaths, his route's next step blocked by a fireball, while the move that lived went another way, up the
    -- other ladder or round): when he'd wait at a blocked ladder or gap jump, that step costs this much more in his route for 240
    -- frames, so another way to the same target is taken if there is one (the usual checks judge its first step)
    c.f_now = f
    c.harvest_hint = (o2.hit ~= nil) or o2.name == "wait"   -- (HARVEST: his danger moments are sampled more often)
    -- (rr1: re-routing at the first blocked frame fired in 65% of games and lost; riv_reroute_wait: only after this many frames
    -- waiting at the same blocked step)
    if o2.name == "wait" and s and (s.kind == "up" or s.kind == "down" or s.kind == "jump") then c.blocked_at = (c.blocked_step == s.kind .. s.x) and (c.blocked_at or 0) + 1 or 1; c.blocked_step = s.kind .. s.x else c.blocked_at = 0; c.blocked_step = nil end
    if params.riv_reroute and o2.name == "wait" and lad == 0 and s and (s.kind == "up" or s.kind == "down" or s.kind == "jump") and not (c.avoid and c.avoid.till > f)
       and (c.blocked_at or 0) >= (params.riv_reroute_wait or 0) then
      if s.kind == "jump" then
        for _, r in ipairs(RIVETS) do if r[1] == fl and c.gone[r[4]] and (s.x == r[2] - 6 or s.x == r[3] + 6) then c.avoid = {kind = "gap", r = r[4], fl = fl, till = f + 240} end end
      else c.avoid = {kind = "ladder", x = s.x, fl = fl, till = f + 240} end
      if c.avoid then c.reroute_n = (c.reroute_n or 0) + 1 end
    end
    -- Matt's review 7 scenarios, drilled (2026-11-25, tools/scenario_drill.py: his destination replayed on every death of the class
    -- against his own play, new dice; the three that held across the class):
    local blocked = (o2.hit or o2.name == "wait") and lad == 0 and o.ham == 0
    c.ru_n = c.ru_n or {}
    -- riv_ru8 (#8: 5 left, on girder 4 about to jump left over 4L's gap back to the bottom hammer, the landing busy; "abandon the
    -- bottom hammer, go down, remove the rivet": his own play 39%, the destination 93% over 59 deaths): the bottom hammer is given
    -- up for the board; 3L becomes the target (down the middle ladder)
    if params.riv_ru8 and blocked and target[4] == "LHAM" and fl == 4 and x >= 76 and x <= 135 and not c.ham_tried["LHAM"] then
      local busy = false
      for _, fb in ipairs(fires) do if (math.abs(fb.y - FLOOR_Y[4]) <= 6 and fb.x < 72) or (fb.x < 56 and fb.y > FLOOR_Y[4] - 44 and fb.y < FLOOR_Y[4] + 44) then busy = true end end
      if busy then c.ham_tried["LHAM"] = true; c.why = "the way back to the bottom hammer is blocked: 3L first (Matt)"; c.ru_n[8] = (c.ru_n[8] or 0) + 1 end
    end
    -- riv_ru10 (Matt's review 10, #1, level 5: 5 left, on girder 4 about to jump left over 4L's gap to the left hammer, the way
    -- blocked; "down the ladder to girder 3 instead": the survivor-inclusive drill sl15 had his play 59%, the retreat 89% over 6 s
    -- on 221 such moments. Unlike riv_ru8 (which gave the hammer up for the board and lost 61 vs 139 where it fired at level 5)
    -- this only retreats: down to girder 3 x 84, the hammer stays the target. riv_ru10 = frames; riv_ru10_hold keeps him there
    -- for that long (the drill's move held the spot 5 s), otherwise the retreat ends on arrival
    if params.riv_ru10 and blocked and target[4] == "LHAM" and fl == 4 and x >= 76 and x <= 135 and not c.escape then
      c.escape = {fl = 3, x = 84, till = f + params.riv_ru10, hold = params.riv_ru10_hold}; c.why = "the way to the left hammer is blocked: down to girder 3 first (Matt)"; c.ru_n[10] = (c.ru_n[10] or 0) + 1
    end
    -- riv_ru4 (#4: 2 left, girder 3's right end heading up for 4R / 5R, the way blocked; "should have gone down, stayed near the
    -- right ladder, he could have retreated": 56% -> 68% over 63 deaths): down to girder 2's right ladder for 240 frames
    if params.riv_ru4 and blocked and (target[4] == "4R" or target[4] == "5R") and fl == 3 and x >= 184 and not c.escape then
      c.escape = {fl = 2, x = 200, till = f + 240}; c.why = "retreat down to the right ladder (Matt)"; c.ru_n[4] = (c.ru_n[4] or 0) + 1
    end
    -- riv_ru6 (#6: 3 left, girder 3's middle heading down for 2R, blocked; "he had time to go left and climb": 44% -> 67% over 74
    -- deaths): up the middle ladder to girder 4's middle for 240 frames
    if params.riv_ru6 and blocked and target[4] == "2R" and fl == 3 and x >= 100 and x <= 180 and not c.escape then
      c.escape = {fl = 4, x = 124, till = f + 240}; c.why = "retreat up to girder 4's middle (Matt)"; c.ru_n[6] = (c.ru_n[6] or 0) + 1
    end
    if o2.name == "turn to the fireball behind" and (c.last_opt or "") ~= o2.name then c.face_n = (c.face_n or 0) + 1 end
    if o2.room and not c.room_since then c.room_since = f end
    if o2.pull and (c.last_opt or "") ~= o2.name then c.jumps = c.jumps or {}; c.jumps["pull and jump back"] = (c.jumps["pull and jump back"] or 0) + 1 end
    if o2.m == UP or o2.m == DOWN then c.climb_dir = o2.m; c.ladder_dir = o2.m end
    c.last_opt = o2.name
    if o2.m == LEFT or o2.m == RIGHT then c.walk_dir = o2.m end
    c.why = o2.name .. (o2.hit and (" (could meet one in " .. o2.hit .. ")") or "")
    return o2.m
  end
  -- the edge guard (Matt, 2026-11-25: "we need to eliminate falls"): whatever a rule chose, he never walks past a girder's last
  -- standable pixel (ENDS); his real position is used, as a person feels the edge. The remaining falls were walks to the bottom
  -- hammer at x 30, 2 px from girder 3's end, seen a few frames late.
  function c.decide(o, f, age)
    local m = c.decide_inner(o, f, age)
    local me = o.now or o
    if type(m) == "number" and me and me.x and me.y and (m & JUMP) == 0 then
      local fl = floor_of(me.y)
      if fl and FLOOR_Y[fl] and math.abs(me.y - FLOOR_Y[fl]) <= 2 and ENDS[fl] then
        if (m & LEFT) ~= 0 and me.x <= ENDS[fl][1] + 1 then m = m & ~LEFT; c.edge_stops = (c.edge_stops or 0) + 1 end
        if (m & RIGHT) ~= 0 and me.x >= ENDS[fl][2] - 1 then m = m & ~RIGHT; c.edge_stops = (c.edge_stops or 0) + 1 end
      end
    end
    return m
  end
  return c
end

return R
