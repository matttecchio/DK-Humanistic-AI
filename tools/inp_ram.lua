-- inp_ram.lua (2026-12-11): during -playback of an expert's .inp, dump the machine's RAM (0x6000-0x77FF) at the first frame of play
-- on every rivet board at level >= MINLEVEL (default 5), and the input port IN0 every frame of it, so the board can be rebuilt on
-- dkh (tools/rl/expert_states.lua writes the RAM into a dkh rivet state) and replayed there with the expert's own presses
-- (env.lua "r STATE PRESSES"): training data from how the experts move. Changes nothing.
-- Env: OUTDIR (RAM dumps ID.bin and presses ID.in0, one byte a frame), TAG (a prefix for the ids), MINLEVEL.
local mac = manager.machine
local OUTDIR, TAG = os.getenv("OUTDIR"), os.getenv("TAG") or "x"
local MINLEVEL = tonumber(os.getenv("MINLEVEL") or 5)
local IDX = io.open(OUTDIR .. "/index_" .. TAG .. ".txt", "a")
local sp, in0, pm, on, id, n, PF = nil, nil, nil, false, 0, 0, nil
local function r(a) return sp:read_u8(a) end
emu.register_frame_done(function()
  if not sp then
    local c = mac.devices[":maincpu"]; if not c then return end
    sp = c.spaces["program"]; in0 = mac.ioport.ports[":IN0"]
  end
  n = n + 1
  local m = r(0x600A)
  if on and m ~= 0x0C then
    on = false; PF:close()
    IDX:write(string.format("%s_%03d end frame %d lives %d rivets %d mode %d\n", TAG, id, n, r(0x6228), r(0x6290), m)); IDX:flush()
  end
  if m == 0x0C and pm ~= 0x0C and r(0x6227) == 4 and r(0x6229) >= MINLEVEL then
    on = true; id = id + 1
    local f = io.open(string.format("%s/%s_%03d.bin", OUTDIR, TAG, id), "wb")
    local t = {}
    for a = 0x6000, 0x77FF do t[#t + 1] = string.char(r(a)) end
    f:write(table.concat(t)); f:close()
    PF = io.open(string.format("%s/%s_%03d.in0", OUTDIR, TAG, id), "wb")
    IDX:write(string.format("%s_%03d start frame %d level %d lives %d x %d y %d\n", TAG, id, n, r(0x6229), r(0x6228), r(0x6203), r(0x6205))); IDX:flush()
  end
  pm = m
  if on then PF:write(string.char(in0:read() & 0xFF)) end
end)
emu.add_machine_stop_notifier(function() if on then PF:close() end; IDX:close() end)
