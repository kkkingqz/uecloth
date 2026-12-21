#!/usr/bin/env bash
source "$(dirname "$0")/../OutfitTransfer/env.sh"
folder=$(realpath -e "$1")
body=$(basename "$folder")
cache=$folder/fit/package
mode=${2:-live}
dst=$folder/$mode
g++ -O3 -fPIC -shared "$cost/volume.cpp" -o "$folder/volume.so"
"$py" -I -B "$dressing/restore.py" "$cache" "$dst"
"$py" "$lab/ContinuousOutfit/sequence.py" "$cache" "$dst"
control=Artifacts/VisualWardrobe/2026-12-21_12-30-17Z_MakeHuman104_Pre_V11_Rig_Comparison
cmp "$control/$body/live/joined.npy" "$dst/joined.npy"
cmp "$control/$body/live/main/motion/$body.bin" "$dst/main/motion/$body.bin"
if [[ $mode == timing ]]; then
    echo 'W13_fast0 W13 whole full all base 390 4 4 1 1 0 3 0 999' >"$dst/main/plan.txt"
else
    cat >"$dst/main/plan.txt" <<PLAN
W13_fast0 W13 joined full all base 390 4 4 1 1 0 3 0 999
W13_fast1 W13 stand full all base 36 4 4 1 1 0 3 0 999
PLAN
fi
python3 "$cost/watch.py" "$folder/$mode.host.csv" "$cost/editor.sh" "$dst" "$cache"
