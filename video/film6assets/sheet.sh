#!/bin/sh
# contact sheet: (cd to the image dir) sh /path/sheet.sh out.png COLSxROWS thumbwidth img1 img2 ...   (relative names)
out="$1"; grid="$2"; tw="$3"; shift 3
list=".sheet_list.txt"; : > "$list"
for f in "$@"; do echo "file '$f'" >> "$list"; echo "duration 1" >> "$list"; done
ffmpeg -v error -y -f concat -safe 0 -i "$list" -vf "scale=$tw:-1,tile=${grid}:padding=6:color=0x303030" -frames:v 1 "$out"
rm -f "$list"
