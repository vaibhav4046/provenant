#!/bin/sh
# v4 teaser (SCRIPT_V4.md): hook 0-4.2, 6 s of the three panes 26.1-32.1 (start click 26.19, payee halt 31.1), end card 66.6-71.4 = 15.0 s
# Usage: sh teaser4.sh in_16x9_v4_raw.mp4 out_teaser_raw.mp4   (40 ms audio fades at each join; never plays audio)
set -e
F=0.04
ffmpeg -v error -y -i "$1" -filter_complex "
[0:v]trim=0:4.2,setpts=PTS-STARTPTS[v0];[0:a]atrim=0:4.2,asetpts=PTS-STARTPTS,afade=t=out:st=4.16:d=$F[a0];
[0:v]trim=26.1:32.1,setpts=PTS-STARTPTS[v1];[0:a]atrim=26.1:32.1,asetpts=PTS-STARTPTS,afade=t=in:d=$F,afade=t=out:st=5.96:d=$F[a1];
[0:v]trim=66.6:71.4,setpts=PTS-STARTPTS[v2];[0:a]atrim=66.6:71.4,asetpts=PTS-STARTPTS,afade=t=in:d=$F[a2];
[v0][a0][v1][a1][v2][a2]concat=n=3:v=1:a=1[v][a]" -map "[v]" -map "[a]" -c:v libx264 -crf 16 -preset slow -pix_fmt yuv420p -r 30 -c:a aac -b:a 192k -ar 48000 "$2"
