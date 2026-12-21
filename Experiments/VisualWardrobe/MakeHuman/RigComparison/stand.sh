#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$(realpath -e "$1")
pack=$out/T/fit/package
d=$out/T_stand
mkdir "$d"
g++ -O3 -fPIC -shared "$cost/volume.cpp" -o "$d/volume.so"
"$py" -I -B "$dressing/restore.py" "$pack" "$d/live" >"$d/prepare.log" 2>&1
"$py" "$trial/standing.py" "$pack" "$d/live" >>"$d/prepare.log" 2>&1
"$cost/editor.sh" "$d/live" "$pack" >"$d/editor.log" 2>&1
"$trial/check_arm.sh" "$out" T_stand
"$py" "$trial/standing.py" "$out"
