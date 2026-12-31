"""Beat-synced (卡點) cinematic reel builder for Rosemont labs.

usage: build_reel.py PLAN.json

PLAN.json:
{
  "lab": "ADG",
  "style": "upbeat" | "hiphop" | "trap" | "slow",
  "music": "track.wav",                 # any audio file
  "beats": "track.beats.json",          # from make_music.py or beats.py
  "music_start": 0.0,                   # where in the song the reel starts (s)
  "cut_every": 2,                       # beats per shot (default upbeat 2, slow 4)
  "title": ["From print", "to polish."],
  "endcard": "EndCards/ADG_EndCard_4.5s.mp4",
  "endcard_seconds": 3.5,
  "size": [1080, 1920],                 # [2160, 3840] for a 4K master
  "fps": 25,
  "natural_sound": 0.0,                 # 0..1 level of the clips' own sound
  "out": "ADG_reel.mp4",
  "shots": [ {"src": "C0074.MP4", "orient": "l"|"r", "in": 2.6, "x": 0.5, "beats": 2}, ... ]
}
orient: "l" = landscape, cropped to 9:16 around x (0..1); "r" = filmed vertically
(camera on its side), rotated 90 degrees clockwise.  "beats" on a shot overrides cut_every.
Cuts land exactly on the song's beats (rounded to the nearest frame).
"""
import json, math, os, subprocess, sys, tempfile

P = json.load(open(sys.argv[1]))
HERE = os.path.dirname(os.path.abspath(__file__))
FONT = P.get("font", os.path.join(HERE, "..", "assets", "fonts", "Montserrat-800.ttf"))
W, H = P.get("size", [1080, 1920]); FPS = P.get("fps", 25)
style = P.get("style", "upbeat"); up = style in ("upbeat", "hiphop", "trap")
every = P.get("cut_every", 2 if up else 4)
B = json.load(open(P["beats"]))
m0 = P.get("music_start", 0.0)
beats = [b - m0 for b in B["beats"] if b >= m0 - 1e-3]
bars = [b - m0 for b in B["bars"] if b >= m0 - 1e-3]
bar_set = set(round(b, 2) for b in bars)

# ---- timeline: shot k starts on beat index idx[k] ----
idx = [0]
for s in P["shots"]:
    idx.append(idx[-1] + s.get("beats", every))
if idx[-1] >= len(beats):
    sys.exit(f"Song too short: shots need {idx[-1]} beats, song has {len(beats)} after music_start")
end_t = beats[idx[-1]]
# end card should start on a downbeat: if not, extend the last shot to the next bar
nxt = [b for b in bars if b >= end_t - 0.02]
if nxt and abs(nxt[0] - end_t) > 0.02:
    j = min(range(len(beats)), key=lambda i: abs(beats[i] - nxt[0]))
    idx[-1] = j; end_t = beats[j]
fr = lambda t: int(round(t * FPS))
cut_f = [fr(beats[i]) for i in idx]          # frame of each cut (first = 0)
cut_f[0] = 0
ec_len = P.get("endcard_seconds", 3.5)
total_f = cut_f[-1] + fr(ec_len)

grade = ("eq=contrast=1.05:brightness=0.025:saturation=1.04:gamma=1.03,"
         "colorbalance=rs=-0.02:bs=0.02:rh=0.02:bh=-0.01,"
         "curves=all='0/0.035 0.25/0.27 0.5/0.53 0.75/0.77 1/1',"
         "unsharp=5:5:0.35:5:5:0.0")

tmp = tempfile.mkdtemp(prefix="reel_", dir=P.get("tmpdir"))
segs = []
for k, s in enumerate(P["shots"]):
    n = cut_f[k + 1] - cut_f[k]; d = n / FPS
    geo = "transpose=1" if s.get("orient", "l") == "r" else f"crop=ih*9/16:ih:(iw-ih*9/16)*{s.get('x', 0.5)}:0"
    on_bar = round(cut_f[k] / FPS, 2) in bar_set or any(abs(cut_f[k] / FPS - b) < 0.03 for b in bars)
    if up:   # punch-in on the cut, then gentle drift
        z = f"(1+0.09*exp(-t/0.11)+0.035*t/{d:.3f})"
        flash = ",eq=brightness='0.22*max(0,1-t/0.12)':eval=frame" if on_bar and k > 0 else ""
    else:    # slow push-in
        z = f"(1+0.06*t/{d:.3f})"
        flash = ""
    vf = (f"{geo},scale=w='{W}*{z}':h=-2:eval=frame:flags=bicubic,crop={W}:{H},{grade}{flash},"
          f"noise=alls=2:allf=t,fps={FPS},format=yuv420p,setsar=1")
    out = os.path.join(tmp, f"s{k:02d}.mp4")
    cmd = ["ffmpeg", "-v", "error", "-y", "-ss", str(s["in"]), "-i", s["src"], "-frames:v", str(n), "-vf", vf, "-an",
           "-c:v", "libx264", "-preset", "medium", "-crf", "13", "-r", str(FPS), out]
    subprocess.run(cmd, check=True); segs.append(out)
    if P.get("natural_sound", 0) > 0:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(s["in"]), "-t", f"{d:.3f}", "-i", s["src"], "-vn",
                        "-af", f"aresample=48000,aformat=channel_layouts=stereo,afade=t=in:d=0.03,afade=t=out:st={max(d-0.05,0):.3f}:d=0.05,apad,atrim=0:{d:.3f}",
                        os.path.join(tmp, f"a{k:02d}.wav")], check=True)
# end card
ec = os.path.join(tmp, "end.mp4")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", P["endcard"], "-frames:v", str(fr(ec_len)),
                "-vf", f"scale={W}:{H},fps={FPS},format=yuv420p,setsar=1,fade=t=out:st={ec_len-0.4}:d=0.4", "-an",
                "-c:v", "libx264", "-preset", "medium", "-crf", "13", "-r", str(FPS), ec], check=True)
segs.append(ec)
lst = os.path.join(tmp, "list.txt"); open(lst, "w").write("".join(f"file '{p}'\n" for p in segs))
body = os.path.join(tmp, "body.mp4")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", body], check=True)

# ---- title + music ----
T = P.get("title") or []
fs = int(W * 0.082); y1 = int(H * 0.72); y2 = y1 + int(fs * 1.2)
def alpha(t_in, t_out):
    return f"if(lt(t,{t_in}),0,if(lt(t,{t_in}+0.12),(t-{t_in})/0.12,if(lt(t,{t_out}),1,if(lt(t,{t_out}+0.3),({t_out}+0.3-t)/0.3,0))))"
tl = []
title_out = cut_f[min(2, len(cut_f) - 2)] / FPS - 0.15          # title stays over the first two shots
b1 = beats[1] if up else 0.4; b2 = beats[2] if up else 0.9      # upbeat: words land on beats
for i, (line, col, yy, tin) in enumerate([(T[0], "white", y1, b1) if len(T) > 0 else None,
                                         (T[1], "0x22c5ca", y2, b2) if len(T) > 1 else None][:len(T)]):
    txt = line.replace("'", "\u2019").replace(":", "\\:")
    tl.append(f"drawtext=fontfile={FONT}:text='{txt}':fontsize={fs}:fontcolor={col}:x=(w-tw)/2:y={yy}:"
              f"shadowcolor=black@0.45:shadowy=3:alpha='{alpha(tin, title_out)}'")
vchain = ",".join(tl) if tl else "null"
dur = total_f / FPS
music = ["-ss", str(m0), "-t", f"{dur + 0.5:.3f}", "-i", P["music"]]
af = f"[1:a]aresample=48000,aformat=channel_layouts=stereo,afade=t=out:st={dur-1.2:.3f}:d=1.2,atrim=0:{dur:.3f}[m]"
inputs = ["-i", body] + music
if P.get("natural_sound", 0) > 0:
    alst = os.path.join(tmp, "alist.txt")
    open(alst, "w").write("".join(f"file '{os.path.join(tmp, f'a{k:02d}.wav')}'\n" for k in range(len(P['shots']))))
    nat = os.path.join(tmp, "nat.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", alst, "-c", "copy", nat], check=True)
    inputs += ["-i", nat]
    af += f";[2:a]volume={P['natural_sound']},apad,atrim=0:{dur:.3f}[n];[m][n]amix=inputs=2:normalize=0[am]"
    amap = "[am]"
else:
    amap = "[m]"
out = P.get("out", f"{P.get('lab','reel')}_{style}.mp4")
subprocess.run(["ffmpeg", "-v", "error", "-y"] + inputs + ["-filter_complex", f"[0:v]{vchain}[v];{af}",
                "-map", "[v]", "-map", amap, "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p",
                "-profile:v", "high", "-movflags", "+faststart", "-c:a", "aac", "-b:a", "256k", "-r", str(FPS),
                "-t", f"{dur:.3f}", out], check=True)
json.dump(dict(cuts_s=[round(f / FPS, 3) for f in cut_f], beats_used=[round(beats[i], 3) for i in idx],
               duration=round(dur, 2)), open(out.rsplit(".", 1)[0] + ".cuts.json", "w"), indent=1)
print(f"{out}: {len(P['shots'])} shots, {dur:.1f}s, cuts at", [round(f / FPS, 2) for f in cut_f])
