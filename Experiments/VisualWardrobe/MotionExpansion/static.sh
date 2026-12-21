#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$(realpath -e "$1")
for key in New1 New2; do
    (time "$py" -u "$motion_exp/combined.py" "$out" "$key") >"$out/$key.static.log" 2>&1
done
