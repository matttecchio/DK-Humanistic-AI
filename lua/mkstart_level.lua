-- mkstart_level.lua (2026-11-30): rivet-board starts for a later level, from the level-1 ones. Loads STATE (an r1_ start), pokes the
-- level byte (0x6229) to LEVEL, lets Mario stand until the fireballs (or the timer) take him, and when the game re-initialises the
-- board for the new level (bonus and difficulty from its own tables: 8000 / 5 at level 5) saves the first playable frame as OUT.
-- One life fewer than a fresh game, which the single-board tests ignore. Env: STATE, LEVEL, OUT; MAXF (default 9000).
local mac = manager.machine
local sp
local f, dead_seen, saved = 0, false, false
local STATE, LEVEL, OUT = os.getenv("STATE"), tonumber(os.getenv("LEVEL")), os.getenv("OUT")
local MAXF = tonumber(os.getenv("MAXF") or 9000)
local function r(a) return sp:readv_u8(a) end
emu.register_frame_done(function()
  if not sp then sp = mac.devices[":maincpu"].spaces["program"]; mac:load(STATE); return end
  f = f + 1
  if saved then if f > saved + 2 then mac:exit() end; return end
  if f == 1 then sp:write_u8(0x6229, LEVEL); return end
  local mode, alive = r(0x600A), r(0x6200)
  if not dead_seen and (alive == 0 or mode ~= 0x0C) then dead_seen = true end
  if dead_seen and mode == 0x0C and alive ~= 0 and r(0x6227) == 4 and r(0x6203) < 80 then
    -- the board is back with Mario at the start: save it
    mac:save(OUT)
    io.write(string.format("%s: level %d difficulty %d bonus %d%02d lives %d at frame %d\n", OUT, r(0x6229), r(0x6380), r(0x62B1), r(0x62B0), r(0x6228), f))
    saved = f
  elseif f > MAXF then io.write(string.format("%s: no restart within %d frames (mode %02x alive %d)\n", OUT, MAXF, mode, alive)); mac:exit() end
end)
