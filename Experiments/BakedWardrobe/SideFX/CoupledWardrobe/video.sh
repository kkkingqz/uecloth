#!/usr/bin/env bash
set -euo pipefail
case $1 in
    skirt) count=437; movie=Skirt ;;
    tee) count=271; movie=Tee ;;
    *) exit 2 ;;
esac
dir=$(cd "$(dirname "$0")" && pwd)
blender=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
unset DISPLAY WAYLAND_DISPLAY SHFS OCL_ICD_VENDORS
export PYTHONDONTWRITEBYTECODE=1
if [[ ${2:-} != --encode ]];then
    "$blender" -b -t 8 --factory-startup --python-exit-code 1 -P "$dir/../MovingChambers/blender.py" -- "$1" --coupled >"$1/blender.log" 2>&1
fi
grep -x "Verified Vellum frames $count" "$1/blender.log"
test "$(find "$1/frames" -name '*.png' | wc -l)" -eq "$count"
dest=$(pwd -P)
out="SF7_Anny_S_Coupled_${movie}.mp4"
flatpak run --command=ffmpeg org.blender.Blender -nostdin -v error -framerate 30 -start_number 0 \
    -i "$dest/$1/frames/%04d.png" -c:v libx264 -threads 10 -preset fast -crf 15 -pix_fmt yuv420p \
    -movflags +faststart -metadata title="TRP SF7 · $movie · 0.5x" "$dest/$out" >"$1/encode.log" 2>&1
flatpak run --command=ffprobe org.blender.Blender -v error -count_frames -select_streams v:0 \
    -show_entries stream=width,height,r_frame_rate,nb_read_frames -of csv=p=0 "$dest/$out" >"$1/video.log"
grep -x "1920,1080,30/1,$count" "$1/video.log"
sha256sum "$out" >"$1/video.sha256"
