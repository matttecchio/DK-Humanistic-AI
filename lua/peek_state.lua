-- peek_state.lua (2026-11-30): loads start state STATE, optionally pokes LEVEL into the level byte (0x6229) and the difficulty
-- (0x6380), then runs N frames with no input and reports the bonus timer, the fireball count and the difficulty along the way:
-- does a level-1 rivet start poked to level 5 behave like a level-5 board? (The game reads these bytes to pace the timer, the
-- fireball release and their speed.)
local mac = manager.machine
local sp
local f = 0
local STATE = os.getenv("STATE") or "r1_000"
local LEVEL = tonumber(os.getenv("LEVEL") or "")
local N = tonumber(os.getenv("FRAMES") or 3600)
local function r(a) return sp:readv_u8(a) end
emu.register_frame_done(function()
  if not sp then
    sp = mac.devices[":maincpu"].spaces["program"]
    mac:load(STATE)
    return
  end
  f = f + 1
  if f == 1 then
    io.write(string.format("loaded %s: board %d level 0x6229=%d difficulty 0x6380=%d bonus %d%02d (62B1/62B0) mario %d,%d fireballs %d\n",
      STATE, r(0x6227), r(0x6229), r(0x6380), r(0x62B1), r(0x62B0), r(0x6203), r(0x6205), (function() local n = 0; for k = 0, 4 do if r(0x6400 + 0x20 * k) & 1 == 1 then n = n + 1 end end; return n end)()))
    if LEVEL then sp:write_u8(0x6229, LEVEL); io.write(string.format("poked level -> %d\n", LEVEL)) end
  end
  if f % 600 == 0 or f == 2 then
    local n = 0; for k = 0, 4 do if r(0x6400 + 0x20 * k) & 1 == 1 then n = n + 1 end end
    io.write(string.format("f=%5d bonus %d%02d difficulty %d fireballs %d level %d mode %02x alive %d\n", f, r(0x62B1), r(0x62B0), r(0x6380), n, r(0x6229), r(0x600A), r(0x6200)))
  end
  if f >= N then mac:exit() end
end)
