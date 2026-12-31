"""Detect beats/bars in any song.
usage: beats.py SONG [--style upbeat|slow] [--start S] [--bpm N] -> SONG.beats.json
--style limits the tempo search (slow 55-100 bpm, upbeat 95-150) to avoid
double/half-time mistakes; --bpm forces a tempo you know."""
import json, argparse, numpy as np, librosa
ap = argparse.ArgumentParser(); ap.add_argument('song')
ap.add_argument('--start', type=float, default=0.0); ap.add_argument('--bpm', type=float)
ap.add_argument('--style', default='upbeat', choices=['upbeat', 'slow', 'hiphop', 'trap'])
a = ap.parse_args()
y, sr = librosa.load(a.song, sr=22050, mono=True, offset=a.start)
o = librosa.onset.onset_strength(y=y, sr=sr)
lo, hi = {'slow': (55, 100), 'hiphop': (70, 105), 'upbeat': (95, 150), 'trap': (125, 160)}[a.style]
if a.bpm: bpm = a.bpm
else:
    tg = librosa.feature.tempogram(onset_envelope=o, sr=sr)
    freqs = librosa.tempo_frequencies(tg.shape[0], sr=sr)
    score = tg.mean(axis=1); m = (freqs >= lo) & (freqs <= hi)
    bpm = float(freqs[m][np.argmax(score[m])])
tempo, bf = librosa.beat.beat_track(onset_envelope=o, sr=sr, bpm=bpm, tightness=400, units='frames')
bt = librosa.frames_to_time(bf, sr=sr)
# downbeat phase: chords usually change on beat 1 -> biggest harmonic change per beat
yh = librosa.effects.harmonic(y)
ch = librosa.feature.chroma_cqt(y=yh, sr=sr)
# sync() column j covers [beat j-1, beat j); column k+1 starts at beat k
cs = librosa.util.sync(ch, bf, aggregate=np.median)
d = np.r_[0, np.linalg.norm(np.diff(cs, axis=1), axis=0)]    # d[j]: change entering column j
nov = np.r_[d[1:], 0][:len(bf)]                              # change arriving at beat k
# kick drum energy (below ~150 Hz) right at each beat: beat 1 almost always has a kick
S = librosa.feature.melspectrogram(y=y, sr=sr, n_mels=64, fmax=8000)
lowo = librosa.onset.onset_strength(S=librosa.power_to_db(S[:6]), sr=sr)
kick = np.array([lowo[max(0, f-1):f+2].max() for f in bf])
zn = lambda v: (v - v.mean()) / (v.std() + 1e-9)
nz, kz = zn(nov), zn(kick)
st = [np.mean(nz[p::4]) + 0.6*np.mean(kz[p::4]) for p in range(4)]
ph = int(np.argmax(st)); bars = bt[ph::4]
json.dump(dict(bpm=round(bpm, 2), beat=60/bpm, beats=[round(float(b), 4) for b in bt], bars=[round(float(b), 4) for b in bars], duration=round(len(y)/sr, 3), source_start=a.start, style=a.style), open(a.song.rsplit('.', 1)[0] + '.beats.json', 'w'), indent=1)
print('tempo', round(bpm, 1), 'beats', len(bt), 'bars', len(bars), 'first downbeat', round(float(bars[0]), 2) if len(bars) else None)
