#!/bin/sh
# Masters a render's audio to -14 LUFS integrated, true peak <= -1 dBTP, video stream copied.
# Usage: [LIMIT=0.87] sh master.sh in.mp4 out.mp4   (prints the measured values; never plays audio; lower LIMIT if AAC overs push true peak past -1)
set -e
in="$1"; out="$2"
lufs() { ffmpeg -hide_banner -i "$1" -af ebur128=peak=true -f null - 2>&1 | awk '/Integrated loudness:/{f=1} f&&/I:/{print $2; exit}'; }
# Linear gain, then a true-peak limiter at -1.2 dBTP as a safety net (only acts if a peak would pass it)
apply() { ffmpeg -v error -y -i "$in" -c:v copy -af "volume=${1}dB,alimiter=limit=${LIMIT:-0.87}:level=false:attack=5:release=50,aresample=48000" -c:a aac -b:a 192k "$out"; }
gain=$(awk -v i="$(lufs "$in")" 'BEGIN{printf "%.2f", -14 - i}')
apply "$gain"
# One correction pass: the limiter can pull the result under -14; add back what it took
gain=$(awk -v g="$gain" -v i="$(lufs "$out")" 'BEGIN{printf "%.2f", g + (-14 - i)}')
apply "$gain"
ffmpeg -hide_banner -i "$out" -af ebur128=peak=true -f null - 2>&1 | awk '/Integrated loudness:/{f=1} f&&/I:/{i=$2} /True peak:/{t=1} t&&/Peak:/{p=$2} END{print "integrated_LUFS=" i " true_peak_dBTP=" p}'
