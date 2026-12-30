#!/bin/bash
# one strip per clip: 5 frames at 10..90%, 384x216 each, labelled
D=/tmp/claude-0/s/148591520477/scratchpad/footage/CLAUDE; O=/tmp/claude-0/s/148591520477/scratchpad/sheets; mkdir -p $O
for f in $D/*.MP4; do n=$(basename $f .MP4); [ -f $O/$n.png ] && continue
 dur=$(ffprobe -v error -show_entries format=duration -of csv=p=0 $f)
 args=(); i=0
 for p in 0.08 0.3 0.5 0.7 0.92; do t=$(python3 -c "print($dur*$p)"); args+=(-ss $t -i $f); done
 ffmpeg -v error -y "${args[@]}" -filter_complex "[0:v]scale=384:216,trim=end_frame=1[a];[1:v]scale=384:216,trim=end_frame=1[b];[2:v]scale=384:216,trim=end_frame=1[c];[3:v]scale=384:216,trim=end_frame=1[d];[4:v]scale=384:216,trim=end_frame=1[e];[a][b][c][d][e]hstack=5,drawtext=text='$n  ($(printf %.0f $dur)s)':x=8:y=8:fontsize=22:fontcolor=yellow:box=1:boxcolor=black@0.6" -frames:v 1 $O/$n.png
done
