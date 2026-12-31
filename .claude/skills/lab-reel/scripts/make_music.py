"""Original royalty-free backing track generator for lab reels.
usage: make_music.py upbeat|slow|hiphop OUT.wav [--seconds 32] [--seed 1]
Writes OUT.wav (48k stereo) and OUT.beats.json (beat times, bar starts, bpm).
"""
import sys, json, argparse, numpy as np, soundfile as sf
SR = 48000
ap = argparse.ArgumentParser(); ap.add_argument('style'); ap.add_argument('out')
ap.add_argument('--seconds', type=float, default=32); ap.add_argument('--seed', type=int, default=1)
a = ap.parse_args(); rng = np.random.default_rng(a.seed)
up = a.style == 'upbeat'; hh = a.style == 'hiphop'
bpm = 118 if up else (90 if hh else 72)
beat = 60 / bpm; bar = 4 * beat
nbars = int(np.ceil(a.seconds / bar)) + 1
N = int((nbars * bar + 4) * SR)
L = np.zeros(N); R = np.zeros(N)
t_ = lambda d: np.arange(int(d * SR)) / SR
def add(sig, t, pan=0.0, g=1.0):
    i = int(t * SR); j = min(N, i + len(sig)); s = sig[: j - i] * g
    L[i:j] += s * (1 - pan) ** 0.5 * 1.0; R[i:j] += s * (1 + pan) ** 0.5 * 1.0
def lp(x, a_=0.05):  # one-pole lowpass
    y = np.empty_like(x); acc = 0.0
    for k in range(len(x)): acc += a_ * (x[k] - acc); y[k] = acc
    return y
def env(n, att, rel):
    e = np.ones(n); A = max(1, int(att * SR)); e[:A] = np.linspace(0, 1, A)
    Rr = max(1, int(rel * SR)); e[-Rr:] *= np.linspace(1, 0, Rr); return e
def kick(): t = t_(0.45); f = 50 + 110 * np.exp(-t * 28); return np.sin(2*np.pi*np.cumsum(f)/SR) * np.exp(-t * 7)
def snare():
    t = t_(0.25); n = rng.standard_normal(len(t)); n = n - lp(n, 0.25)
    return (0.6 * n + 0.4 * np.sin(2*np.pi*190*t)) * np.exp(-t * 18)
def hat(o=False):
    t = t_(0.18 if o else 0.05); n = rng.standard_normal(len(t)); n = n - lp(n, 0.6); return n * np.exp(-t * (14 if o else 70))
def saw(f, d):
    t = t_(d); return sum(np.sin(2*np.pi*f*k*t)/k for k in range(1, 8))
def pad(freqs, d):
    t = t_(d); s = np.zeros(len(t))
    for f in freqs:
        for det in (-0.12, 0.0, 0.11): s += np.sin(2*np.pi*f*(1+det/100)*t) + 0.3*np.sin(2*np.pi*2*f*(1+det/100)*t)
    return s / (len(freqs) * 3) * env(len(t), 0.6 if not up else 0.08, 0.8)
def keys(f, d):
    t = t_(d); s = np.sin(2*np.pi*f*t) + 0.4*np.sin(2*np.pi*2*f*t)*np.exp(-t*3) + 0.15*np.sin(2*np.pi*3*f*t)*np.exp(-t*5)
    return s * np.exp(-t * (2.2 if not up else 6)) * env(len(t), 0.005, 0.05)
n2f = lambda m: 440 * 2 ** ((m - 69) / 12)
# vi-IV-I-V in C:  Am F C G   (hip-hop: Am7 Fmaj7 Dm7 Em7, lo-fi voicings)
prog = [(57, [57, 60, 64]), (53, [53, 57, 60]), (48, [55, 60, 64]), (55, [55, 59, 62])]
if hh: prog = [(45, [57, 60, 64, 67]), (41, [53, 57, 60, 64]), (50, [53, 57, 60, 62]), (52, [55, 59, 62, 64])]
def kick808(d=0.7):
    t = t_(d); f = 42 + 70*np.exp(-t*35); return np.tanh(2.2*np.sin(2*np.pi*np.cumsum(f)/SR)*np.exp(-t*4.5))
def bass808(f, d):
    t = t_(d); g = 1 + 0.5*np.exp(-t*30); return np.tanh(1.6*np.sin(2*np.pi*f*g*t))*np.exp(-t*1.6)*env(len(t), 0.003, 0.08)
def clap():
    t = t_(0.3); n = rng.standard_normal(len(t)); n = n - lp(n, 0.35)
    e = sum(np.exp(-np.maximum(t-o, 0)*60)*(t >= o) for o in (0, .012, .024)); sn = snare(); sn = np.pad(sn, (0, max(0, len(t)-len(sn))))[:len(t)]; return n*e*0.8 + sn*0.5
beats = []; bars = []
end_bar = nbars - 1
for b in range(nbars):
    t0 = b * bar; root, ch = prog[b % 4]; bars.append(round(t0, 4))
    for k in range(4): beats.append(round(t0 + k * beat, 4))
    last = b == end_bar
    if last:  # final hit + ring out
        add(kick(), t0, g=0.9); add(pad([n2f(m) for m in [57, 60, 64, 69]], bar * 2), t0, g=0.5)
        for i, m in enumerate([69, 72, 76]): add(keys(n2f(m), 3.0), t0 + i * 0.04, pan=(-0.3 + 0.3*i), g=0.35)
        break
    intro = b < (1 if up else 1)
    add(pad([n2f(m) for m in ch], bar + 0.6), t0, g=0.45 if up else 0.6)
    if hh:
        sw = beat/2 * 0.58      # swung 8ths
        if not intro:
            for k in (0, 2.5): add(kick808(), t0 + k*beat, g=0.85)
            if b % 2 == 1: add(kick808(), t0 + 3.5*beat, g=0.55)
            for k in (1, 3): add(clap(), t0 + k*beat, g=0.5)
            for k in range(4):
                add(hat(), t0 + k*beat, pan=0.3, g=0.10); add(hat(), t0 + k*beat + sw, pan=0.3, g=0.06)
            if b % 4 == 3:  # hat roll before the next bar
                for r in range(6): add(hat(), t0 + 3*beat + r*beat/6, pan=0.3, g=0.05)
            add(bass808(n2f(root), beat*2.4), t0, g=0.6); add(bass808(n2f(root), beat*1.2), t0 + 2.5*beat, g=0.45)
        for i, m in enumerate(ch): add(keys(n2f(m), bar*0.95), t0 + i*0.018, pan=(-0.25 + 0.17*i), g=0.20)
        add(pad([n2f(m) for m in ch], bar + 0.4), t0, g=0.25)
    elif up:
        if not intro:
            for k in range(4): add(kick(), t0 + k*beat, g=0.95)
            for k in (1, 3): add(snare(), t0 + k*beat, g=0.45)
            for k in range(8): add(hat(k % 2 == 1), t0 + k*beat/2, pan=0.3, g=0.12 if k % 2 == 0 else 0.08)
            bass = lp(saw(n2f(root - 12), bar), 0.02)
            for k in range(8):  # offbeat pumping bass
                s = bass[int(k*beat/2*SR): int((k*beat/2 + beat/2.2)*SR)]
                if k % 2 == 1: add(s * env(len(s), 0.005, 0.05), t0 + k*beat/2, g=0.55)
        arp = ch + [ch[0] + 12]
        for k in range(8): add(keys(n2f(arp[k % 4] + 12), 0.5), t0 + k*beat/2, pan=(-0.4 if k % 2 else 0.4), g=0.16)
    else:
        if not intro:
            add(kick() * 0.6, t0, g=0.55); add(kick() * 0.6, t0 + 2*beat, g=0.35)
            add(snare() * 0.5, t0 + 2*beat, g=0.18)
            for k in range(4): add(hat(), t0 + k*beat + beat/2, pan=0.25, g=0.05)
        add(lp(saw(n2f(root - 12), bar), 0.01) * env(int(bar*SR), 0.3, 0.6), t0, g=0.35)
        mel = [ch[2] + 12, ch[1] + 12, ch[0] + 12, ch[1] + 12]
        for k in range(4): add(keys(n2f(mel[k]), 2.5), t0 + k*beat, pan=(-0.3 + 0.2*k), g=0.22)
# simple stereo reverb (feedback delays)
def verb(x, mix):
    y = x.copy()
    for d, g in ((0.031, .5), (0.047, .45), (0.071, .4), (0.113, .35), (0.167, .3)):
        k = int(d * SR); z = np.zeros_like(x); z[k:] = x[:-k] * g; y += lp(z, 0.3)
    return x * (1 - mix) + y * mix
L = verb(L, 0.35 if up else (0.25 if hh else 0.5)); R = verb(R, 0.35 if up else (0.25 if hh else 0.5))
if hh:  # vinyl crackle + gentle lo-fi top cut
    cr = (rng.random(len(L)) > 0.9993) * rng.standard_normal(len(L)) * 0.25 + rng.standard_normal(len(L)) * 0.002
    L = lp(L, 0.55) + cr; R = lp(R, 0.55) + cr
total = end_bar * bar + 3.5
L = L[: int(total * SR)]; R = R[: int(total * SR)]
x = np.stack([L, R], 1); x /= np.max(np.abs(x)) + 1e-9; x = np.tanh(x * 1.4) * 0.89
fo = int(1.2 * SR); x[-fo:] *= np.linspace(1, 0, fo)[:, None]
sf.write(a.out, x.astype(np.float32), SR)
json.dump(dict(bpm=bpm, beat=beat, beats=[b for b in beats if b <= end_bar*bar + 1e-3], bars=bars[:end_bar+1], final_hit=round(end_bar*bar, 4), duration=round(total, 3), style=a.style), open(a.out.rsplit('.', 1)[0] + '.beats.json', 'w'), indent=1)
print(a.style, bpm, 'bpm', round(total, 1), 's, final hit at', round(end_bar*bar, 2))
