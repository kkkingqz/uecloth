#!/usr/bin/env bash
# A fresh UE process per motion, same two static forms on each figure.
source "$(dirname "$0")/env.sh"
out=$(realpath -e "$1")
jobs=()
for key in New1 New2; do
    cache=$out/$(cat "$out/$key.trial")/$key/fit/package
    for trial in known combined; do
        d=$out/$trial/$key
        mkdir -p "$d"
        "$motion_exp/live.sh" "$d" "$cache" "$trial" >"$d/live.log" 2>&1
        "$motion_exp/audit.sh" "$d" "$cache" >"$d/audit.log" 2>&1 &
        jobs+=("$!")
    done
done
for pid in "${jobs[@]}"; do wait "$pid"; done
