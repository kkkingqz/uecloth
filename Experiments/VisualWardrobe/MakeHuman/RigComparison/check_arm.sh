#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$(realpath -e "$1")
shift
for variant in "$@"; do
    d=$out/$variant
    "$here/compile.sh" "$d" >"$d/compile.log" 2>&1
    "$py" "$cross/audit.py" "$out/${variant:0:1}/fit/package" "$d/live" >"$d/check.log" 2>&1
    "$py" "$trial/kinematics.py" "$out" "$archive" "$variant" >"$d/track.log" 2>&1
    "$py" "$trial/locate.py" "$out" "$variant" >"$d/location.log" 2>&1
done
