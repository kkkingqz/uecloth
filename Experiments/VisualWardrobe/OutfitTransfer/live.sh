#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$(realpath -e "$1")
body=$2
folder=$out/$body
cache=$folder/fit/package
dst=$folder/live
g++ -O3 -fPIC -shared "$cost/volume.cpp" -o "$folder/volume.so"
"$py" -I -B "$dressing/restore.py" "$cache" "$dst"
"$py" "$transfer/plan.py" "$cache" "$dst" "$body"
python3 "$cost/watch.py" "$folder/host.csv" "$cost/editor.sh" "$dst" "$cache"
