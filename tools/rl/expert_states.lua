-- expert_states.lua (2026-12-11), run by dkh: rebuild the experts' rivet boards (tools/inp_ram.lua dumps) as dkh states. For each
-- id in $EXLIST: load the base state $EXBASE (a level-5 rivet board start), write the expert's work RAM (0x6000-0x6BFF, which holds
-- the whole game: Mario, fireballs, rivets, timer, the random number and the stack) over it, and save $DKH_STATES/$EXOUT/ID.
-- Video and sprite RAM stay the base's (the board's start looks the same; the sprites are copied from work RAM every frame).
local mac = manager.machine
local DIR, BASE, OUT = os.getenv("EXDIR"), os.getenv("EXBASE") or "r5_000", os.getenv("EXOUT") or "exs"
local ids = {}
for l in io.lines(os.getenv("EXLIST")) do ids[#ids + 1] = l end
local sp, i, step = nil, 0, 0
emu.register_frame_done(function()
  if not sp then sp = mac.devices[":maincpu"].spaces["program"] end
  if step == 0 then
    i = i + 1
    if i > #ids then mac:exit(); return end
    mac:load(BASE); step = 1; return
  end
  local f = io.open(string.format("%s/%s.bin", DIR, ids[i]), "rb"); local b = f:read("a"); f:close()
  for a = 0, 0x0BFF do sp:write_u8(0x6000 + a, b:byte(a + 1)) end
  mac:save(OUT .. "/" .. ids[i]); step = 0
  io.write(ids[i], "\n"); io.flush()
end)
