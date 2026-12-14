-- moments_info.lua (dkh): loads each saved moment named in LIST (one state name a line) and prints "name rivets_left x y level"
-- to OUT, so the trainer can pick starts by how far the board has got. Env: LIST, OUT.
local mac = manager.machine
local sp, names, i, out = nil, {}, 0, nil
for l in io.lines(os.getenv("LIST")) do names[#names + 1] = l end
local function r(a) return sp:readv_u8(a) end
local loading = false
emu.register_frame_done(function()
  if not sp then sp = mac.devices[":maincpu"].spaces["program"]; out = io.open(os.getenv("OUT"), "w") end
  if loading then out:write(string.format("%s %d %d %d %d\n", names[i], r(0x6290), r(0x6203), r(0x6205), r(0x6229))); loading = false end
  i = i + 1
  if i > #names then out:close(); mac:exit(); return end
  mac:load(names[i]); loading = true
end)
