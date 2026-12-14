-- record_inp.lua (2026-12-01): during a MAME -playback of an expert's .inp, writes the real screen for frames FROM..TO to OUT_RAW
-- (raw bgra, 256x224 a frame), then exits. The frame counter is the screen's frame count, as in the traces.
local mac = manager.machine
local FROM, TO, OUT = tonumber(os.getenv("FROM")), tonumber(os.getenv("TO")), os.getenv("OUT_RAW")
local out, f = nil, 0
emu.register_frame_done(function()
  f = f + 1
  if f >= FROM and f <= TO then
    if not out then out = io.open(OUT, "wb") end
    out:write((mac.screens[":screen"]:pixels()))
  elseif f > TO then if out then out:close() end; mac:exit() end
end)
