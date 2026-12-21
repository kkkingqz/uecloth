#!/usr/bin/env bash
# UE 5.9 editor. Use only known, already fitted Anny 2403 profiles.
source "$(dirname "$0")/../../OutfitTransfer/env.sh"
trial=$lab/MakeHuman/ShoulderFollow
mode=${1:-play}
body=${2:-S}
item=${3:-W09_W21}
case "$mode" in studio|preview|play|check) ;; *) exit 2 ;; esac
case "$body" in B|S|T) ;; *) exit 2 ;; esac
case "$item" in W09|W21|W44|W09_W21|W09_W44) ;; *) exit 2 ;; esac
out=$(realpath "$(trp_result_directory "$root" "Shoulder_Follow_${mode}_${body}_${item}")")
echo "$out"
git rev-parse HEAD >"$out/base"
if [[ $mode == studio || $mode == preview ]]; then
    "$py" "$trial/shoulder_inputs.py" studio Artifacts/makehuman104 "$out/studio"
    if [[ $mode == studio ]]; then
        "$lab/TissueLab/editor.sh" "$out/studio" play >"$out/editor.log" 2>&1
    else
        "$lab/TissueLab/editor.sh" "$out/studio" preview "$out/preview" >"$out/editor.log" 2>&1
        grep 'TRP_SHOULDER_PREVIEW' "$out/editor.log"
        grep 'TRP_TISSUE_PREVIEW_COMPLETE' "$out/editor.log"
    fi
    exit
fi
pack=$(realpath -e "Artifacts/wardrobe104/$body/fit/package")
dst=$out/live
"$py" -I -B "$dressing/restore.py" "$pack" "$dst" >"$out/prepare.log" 2>&1
"$py" "$trial/shoulder_inputs.py" "$mode" "$pack" "$dst" "$item" >>"$out/prepare.log" 2>&1
g++ -O3 -fPIC -shared "$cost/volume.cpp" -o "$out/volume.so"
if [[ $mode == play ]]; then
    "$cost/editor.sh" "$dst" "$pack" shoulder >"$out/editor.log" 2>&1
else
    "$cost/editor.sh" "$dst" "$pack" shoulder-check >"$out/editor.log" 2>&1
    "$py" "$trial/measure.py" "$pack" "$dst" "$item" >"$out/measure.log" 2>&1
    cat "$out/movement.csv"
fi
