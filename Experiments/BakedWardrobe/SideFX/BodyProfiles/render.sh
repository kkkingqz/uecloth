#!/usr/bin/env bash
set -euo pipefail
unset DISPLAY WAYLAND_DISPLAY SHFS OCL_ICD_VENDORS
export PYTHONDONTWRITEBYTECODE=1
here=$(cd "$(dirname "$0")" && pwd)
blender=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
"$blender" -b -t 8 --factory-startup --python-exit-code 1 -P "$here/preview.py" -- --lineup >lineup.log 2>&1
"$blender" -b -t 8 --factory-startup --python-exit-code 1 -P "$here/preview.py" >render.log 2>&1
grep -x "Verified B and T 318" render.log
test "$(find frames -name '*.png' |wc -l)" -eq 318
dest=$(pwd -P)
out=SF7_Anny_B_T_Motion.mp4
flatpak run --command=ffmpeg org.blender.Blender -nostdin -v error -framerate 30 -start_number 0 \
  -i "$dest/frames/%04d.png" -c:v libx264 -threads 10 -preset fast -crf 15 -pix_fmt yuv420p \
  -movflags +faststart -metadata title="TRP SF7 · Anny B & T · 0.5x" "$dest/$out" >encode.log 2>&1
flatpak run --command=ffprobe org.blender.Blender -v error -count_frames -select_streams v:0 \
  -show_entries stream=width,height,r_frame_rate,nb_read_frames -of csv=p=0 "$dest/$out" >video.log
grep -x "1920,1080,30/1,318" video.log
sha256sum "$out" SF7_Anny_S_B_T.png >video.sha256
