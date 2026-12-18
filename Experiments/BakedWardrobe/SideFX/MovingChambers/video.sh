#!/usr/bin/env bash
# Run from the measurement directory. Keep the input frames until verification.
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
blender=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
unset DISPLAY WAYLAND_DISPLAY SHFS OCL_ICD_VENDORS
export PYTHONDONTWRITEBYTECODE=1
destination="$(pwd -P)"
if [[ ${1:-} != --encode ]];then
    "$blender" -b -t 8 --factory-startup --python-exit-code 1 -P "$lab/blender.py" -- direct >blender.log 2>&1
fi
test "$(find frames -name '*.png'|wc -l)" -eq 557
movie="$destination/SF7_Anny_S_347_Moving_Skirt.mp4"
flatpak run --command=ffmpeg org.blender.Blender -nostdin -v error -framerate 60 -start_number 0 \
    -i "$destination/frames/%04d.png" -c:v libx264 -threads 10 -preset fast -crf 15 -pix_fmt yuv420p \
    -movflags +faststart -metadata title="TRP SF7 · Anny S · Vellum" "$movie" >encode.log 2>&1
flatpak run --command=ffprobe org.blender.Blender -v error -count_frames -select_streams v:0 \
    -show_entries stream=width,height,r_frame_rate,nb_read_frames -of csv=p=0 "$movie" >video_check.log
grep -x '1920,1080,60/1,557' video_check.log
sha256sum SF7_Anny_S_347_Moving_Skirt.mp4 >video.sha256
