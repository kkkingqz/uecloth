#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
folder=$(realpath -e "$1")
cache=$(realpath -e "$2")
route=$3
mode=${4:-live}
dst=$folder/$mode
if [[ $mode == live ]]; then
    g++ -O3 -fPIC -shared "$cost/volume.cpp" -o "$folder/volume.so"
fi
"$py" -I -B "$dressing/restore.py" "$cache" "$dst"
"$py" "$motion_exp/reserve_clip.py" "$cache" "$dst" "$route"
python3 "$cost/watch.py" "$folder/$mode.host.csv" "$cost/editor.sh" "$dst" "$cache"
