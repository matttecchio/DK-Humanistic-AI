-- inp_states.lua (2026-12-04): during -playback of an expert's .inp, save MAME states from their rivet boards at level >= MINLEVEL
-- (default 5): every EVERY frames (default 300) from 300 frames into the board, while play is on (mode 0x0C) and Mario alive. States
-- are named PREFIX%03d (default e5_) from BASE (env) up, into -state_directory; a line per state in OUTLOG: id frame level rivets-left
-- lives score x y hammer. Purpose: run OUR player from the experts' situations (tools/run_batch.py --prefix e5_, MAME mode): if he
-- clears them like they do, their edge is where they put themselves; if he dies like at home, it is how they move. Changes nothing.
local mac = manager.machine
local OUT = io.open(os.getenv("OUTLOG"), "a")
local MINLEVEL = tonumber(os.getenv("MINLEVEL") or 5); local EVERY = tonumber(os.getenv("EVERY") or 300)
local PREFIX = os.getenv("PREFIX") or "e5_"; local id = tonumber(os.getenv("BASE") or 0)
local sp, n, pm, on, b0, last = nil, 0, nil, false, 0, -1e9
local function r(a) return sp:readv_u8(a) end
local function bcd(v) return (v >> 4) * 10 + (v & 15) end
emu.register_frame_done(function()
  if not sp then local c = mac.devices[":maincpu"]; if not c then return end; sp = c.spaces["program"] end
  n = n + 1
  local m = r(0x600A)
  if m == 0x0C and pm ~= 0x0C then on = r(0x6227) == 4 and r(0x6229) >= MINLEVEL; b0 = n; last = -1e9 end
  if m ~= 0x0C then on = false end
  pm = m
  if not on or n - b0 < 300 or n - last < EVERY or r(0x6200) == 0 then return end
  last = n
  local name = string.format("%s%03d", PREFIX, id)
  mac:save(name)
  OUT:write(string.format("%d %d %d %d %d %d %d %d %d\n", id, n, r(0x6229), r(0x6290), r(0x6228), bcd(r(0x60B4)) * 10000 + bcd(r(0x60B3)) * 100 + bcd(r(0x60B2)), r(0x6203), r(0x6205), r(0x6217)))
  OUT:flush()
  id = id + 1
end)
emu.add_machine_stop_notifier(function() OUT:close() end)
