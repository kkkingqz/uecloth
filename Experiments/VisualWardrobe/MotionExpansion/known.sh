#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$(realpath -e "$1")
shift
jobs=()
for b in "$@"; do
    d=$out/motion/$b
    mkdir -p "$d"
    pack=Artifacts/wardrobe104/$b/fit/package
    "$motion_exp/live.sh" "$d" "$pack" motion >"$d/live.log" 2>&1
    "$motion_exp/audit.sh" "$d" "$pack" >"$d/audit.log" 2>&1 &
    jobs+=("$!")
done
for pid in "${jobs[@]}"; do wait "$pid"; done
