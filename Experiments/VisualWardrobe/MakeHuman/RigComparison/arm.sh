#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$(realpath -e "$1")
for spec in S:25:1 S:50:2 T:50:1 S:0:1; do
    IFS=: read -r body percent repeats <<<"$spec"
    d=$out/${body}_$percent
    mkdir "$d"
    pack=$out/$body/fit/package
    dst=$d/live
    g++ -O3 -fPIC -shared "$cost/volume.cpp" -o "$d/volume.so"
    "$py" -I -B "$dressing/restore.py" "$pack" "$dst" >"$d/prepare.log" 2>&1
    "$py" "$trial/shoulder.py" "$pack" "$dst" "$(printf "0.%02d" "$percent")" "$repeats" >>"$d/prepare.log" 2>&1
    "$cost/editor.sh" "$dst" "$pack" >"$d/editor.log" 2>&1
    echo "finished $spec"
done
