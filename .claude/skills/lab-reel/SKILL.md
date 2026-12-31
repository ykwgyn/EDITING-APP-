---
name: lab-reel
description: Edit a beat-synced (卡點) cinematic Instagram/Facebook reel for a Rosemont lab (ADG, Griffen, BCB) from the lab's own footage, with an original generated track or a song the user supplies. Use when the user asks for a reel, a social video, or a 卡點 edit for one of the labs.
---

# Lab reel agent (卡點 cinematic reels)

Cinematic, BRIGHT look (no vignette / no dark corners), hard cuts that land exactly
on the music's beats, Montserrat title, lab end card. Output 1080x1920 9:16, 25 fps.

Scripts in `scripts/` (run them with a Python that has `librosa soundfile numpy`;
if none: `uv venv reelenv && VIRTUAL_ENV=reelenv uv pip install librosa soundfile numpy scipy`).
ffmpeg is required.

## 1. Brief (ask only what is missing)
- Lab: ADG / Griffen / BCB
- Style: **upbeat** (118 bpm, cut every 2 beats ~1s, punch-in + flash on each bar),
  **hiphop** (90 bpm boom-bap, 808 bass, swung hats, cut every 2 beats ~1.3s, punch-in + flash), or
  **trap** (140 bpm half-time melodic rap: nylon-guitar pluck, sliding 808, rolling hats,
  snare on 3; cut every 2 beats = on each kick and snare), or
  **slow** (72 bpm, cut every 4 beats / one bar, slow push-in)
  If the user names a real song ("like X by Y"), make an ORIGINAL track in that genre
  with the closest style above - never imitate the song's melody, lyrics or samples.
- Music: the user's song (file) **or** "make one" (original, royalty-free)
- Footage: Drive folder or uploaded files
- Title (2 short lines) - defaults: ADG "From print / to polish.",
  Griffen "Set in wax. / Made to fit.", BCB "Fired / with care."

## 2. Footage
- Drive connector downloads are capped at 10 MB. For video, read the folder listing
  with the Drive connector, then download each file with
  `curl -L "https://drive.usercontent.google.com/download?id=ID&export=download&confirm=t"`
  (needs drive.usercontent.google.com allowed in the environment network).
- Check each clip: `ffprobe`; Sony XML at the end of the file (`tail -c 300000 f | strings | grep captureFps`)
  gives frame rate. Our Sony a6100 footage is 4K 25p Rec709 (no LUT needed).
- Make contact sheets (see `scripts/contact_sheet_template.sh`) and LOOK at them.
  Clips filmed with the camera on its side look rotated: rotate a frame with
  `transpose=1` to confirm, and mark those shots `"orient": "r"`.
- Skip: blurry frames, flickering light bands, faces (unless the user says the
  person agreed), anything showing patient names.
- Pick moments: sharp, steady, one clear action. Note `in` (seconds) and, for
  landscape shots, `x` (0..1 horizontal position of the subject for the 9:16 crop).

## 3. Music
- **Generate**: decide the shot count first. Upbeat: shots x 2 beats; slow: shots x 4 beats.
  Length in seconds = beats x 60 / bpm (upbeat 118, hiphop 90, trap 140, slow 72 bpm); make it a whole
  number of bars (4 beats).
  `python scripts/make_music.py upbeat|hiphop|trap|slow OUT.wav --seconds S [--seed N]` -> OUT.wav + OUT.beats.json.
  The final hit lands exactly where the end card starts. Different `--seed` = variation.
- **User's song**: `python scripts/beats.py SONG --style upbeat|hiphop|trap|slow [--start S] [--bpm N]`
  -> SONG.beats.json. Pick `music_start` at a strong part (drop / chorus); check the
  bpm printed looks right (slow 55-100, hiphop 70-105, upbeat 95-150, trap 125-160; else pass `--bpm`).
  Remind the user that a commercial song needs a licence for business accounts;
  the safest is adding licensed music in Instagram when posting.

## 4. Build
Write a plan JSON (format documented at the top of `scripts/build_reel.py`):
end card from `assets/endcards/`, title lines, shots in story order
(hook -> process -> hands -> detail -> hero/reveal). Then
`python scripts/build_reel.py plan.json`.
It writes the reel and `*.cuts.json`. Cuts are rounded to the nearest frame (<= 20 ms off).

## 5. Check before sending
- Grab frames (title, a few shots, end card) and look at them: framing, rotation, title legible.
- Verify sync: scene-detect the cuts (`select='gt(scene,0.25)'`) and compare with the
  beats; they should be within one frame.
- Send the reel; say which shots/music were used and what you assumed. Offer a 4K master
  (`"size": [2160, 3840]`) once the user approves.

## Brand rules
Montserrat bold, teal #22c5ca + white on photo, navy #04263b end card, humble wording,
no prices on social posts. `assets/Rosemont_Cinematic_Rec709.cube` is the older,
moodier grade used in the CapCut kit; the reels use the brighter grade in build_reel.py.
