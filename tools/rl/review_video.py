#!/usr/bin/env python3
"""review_video.py DIR OUT.mp4 [N] (2026-12-13): a review reel of the learned player's deaths from env.lua's VIDREC recordings
(search_eval.py --vidrec DIR). Deaths are grouped by kind (fire / fall), girder, rivets left (1-2, 3-4, 5-6, 7-8) and hammer, the
most common groups first, one death from each, up to N (10). Each clip: the last LEAD seconds (8) at full speed, the last second
again at quarter speed, and the death frame held for a second; drawn by vid_render.py (the arcade graphics, MAME's palette).
Writes OUT.txt listing the clips (number, file, group, how many deaths the group has)."""
import collections, glob, os, random, subprocess, sys, tempfile
H = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, f"{H}/tools/rl")
import numpy as np
import vid_render as V

src, out = sys.argv[1], sys.argv[2]
N = int(sys.argv[3]) if len(sys.argv) > 3 else 10
LEAD = int(os.environ.get("LEAD", 8))
FONT = "/System/Library/Fonts/Supplemental/Arial.ttf"


def head(f):
    with open(f, "rb") as h: return h.readline().decode().split()


deaths = []
for f in sorted(glob.glob(f"{src}/*.vid")):
    _, w, gid, out_, lv, left, fl, ham, x, y, n = head(f)
    left = int(left)
    band = "1-2" if left <= 2 else "3-4" if left <= 4 else "5-6" if left <= 6 else "7-8"
    deaths.append({"file": f, "kind": out_, "girder": int(fl), "left": left, "band": band, "ham": int(ham), "x": int(x), "frames": int(n)})
groups = collections.defaultdict(list)
for d in deaths: groups[(d["kind"], d["girder"], d["band"], d["ham"])].append(d)
order = sorted(groups, key=lambda k: -len(groups[k]))
rng = random.Random(1)
chosen = [(k, rng.choice(groups[k])) for k in order[:N]]
print(f"{len(deaths)} deaths in {len(groups)} groups; the {len(chosen)} biggest cover {sum(len(groups[k]) for k, _ in chosen)}")

lines = []
with tempfile.TemporaryDirectory() as td:
    clips = []
    for i, (k, d) in enumerate(chosen, 1):
        body = open(d["file"], "rb").read(); body = body[body.index(b"\n") + 1:]
        n = d["frames"]; first = max(0, n - LEAD * 60)
        frames = [V.draw(np.frombuffer(body[j * 2051 + 3:(j + 1) * 2051], np.uint8), body[j * 2051], body[j * 2051 + 1], body[j * 2051 + 2])
                  for j in range(first, n)]
        slow = [f for f in frames[-60:] for _ in range(4)]
        seq = frames + slow + [frames[-1]] * 60
        raw = f"{td}/{i}.raw"
        with open(raw, "wb") as h:
            for fr in seq: h.write(fr.tobytes())
        kind = "fireball" if d["kind"] == "fire" else "fall"
        top = f"Death {i} of {len(chosen)}"
        sub = f"{kind} on girder {d['girder']}, {d['left']} rivets left{', with the hammer' if d['ham'] else ''}  ({len(groups[k])} of {len(deaths)} deaths like this)"
        txt = lambda s, y, size: f"drawtext=fontfile={FONT}:text='{s}':x=(w-tw)/2:y={y}:fontsize={size}:fontcolor=white"
        esc = lambda t: t.replace(":", "\\:").replace("'", "").replace(",", "\\,")
        mark = f"drawtext=fontfile={FONT}:text='quarter speed':x=(w-tw)/2:y=h-30:fontsize=18:fontcolor=yellow:enable='gte(n\\,{len(frames)})*lt(n\\,{len(frames) + len(slow)})'"
        vf = ",".join(["transpose=2", "scale=672:768:flags=neighbor", "pad=672:880:0:72:color=0x101218", txt(top, 8, 28), txt(esc(sub), 44, 18), mark])
        clip = f"{td}/{i}.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", "256x224", "-r", "60", "-i", raw,
                        "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", clip], check=True)
        os.remove(raw); clips.append(clip)
        lines.append(f"{i} {os.path.basename(d['file'])} {d['kind']} girder {d['girder']} left {d['left']} hammer {d['ham']} x {d['x']}: {len(groups[k])} of {len(deaths)}")
    lst = f"{td}/list.txt"
    open(lst, "w").write("".join(f"file '{c}'\n" for c in clips))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", "-movflags", "+faststart", out], check=True)
open(os.path.splitext(out)[0] + ".txt", "w").write("\n".join(lines) + "\n")
print("\n".join(lines))
