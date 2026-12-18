#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
blender=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
unset DISPLAY WAYLAND_DISPLAY SHFS OCL_ICD_VENDORS
export PYTHONDONTWRITEBYTECODE=1
dest=$(pwd -P)
if [[ $# == 0 ]];then
    "$blender" -b -t 8 --factory-startup --python-exit-code 1 -P "$here/../MovingChambers/blender.py" -- "${STUDIO_GARMENT:-skirt}" --studio >blender.log 2>&1
fi
test "$(find frames -name '*.png'|wc -l)" -eq 437
test "$(wc -l < vertices.csv)" -eq 438
case ${1:-} in
    ""|--encode) movies=(HalfSpeed RealTime Turn) ;;
    --turn) movies=(Turn) ;;
    *) exit 2 ;;
esac
for suffix in "${movies[@]}";do
    rate=30
    start=0
    count=437
    if [[ $suffix == RealTime ]];then rate=60;fi
    if [[ $suffix == Turn ]];then start=261;count=176;fi
    out="SF7_Anny_S_347_Studio_$suffix.mp4"
    flatpak run --command=ffmpeg org.blender.Blender -nostdin -v error -framerate "$rate" -start_number "$start" \
        -i "$dest/frames/%04d.png" -frames:v "$count" -c:v libx264 -threads 10 -preset fast -crf 15 -pix_fmt yuv420p \
        -movflags +faststart -metadata title="TRP SF7 · Studio 347 · $rate fps" "$dest/$out" >"encode-$suffix.log" 2>&1
    flatpak run --command=ffprobe org.blender.Blender -v error -count_frames -select_streams v:0 \
        -show_entries stream=width,height,r_frame_rate,nb_read_frames -of csv=p=0 "$dest/$out" >"video-$suffix.log"
    grep -x "1920,1080,$rate/1,$count" "video-$suffix.log"
done
sha256sum SF7_Anny_S_347_Studio_{HalfSpeed,RealTime,Turn}.mp4 >video.sha256
