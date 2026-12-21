#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$(realpath -e "$1")
"$py" "$motion_exp/fit_summary.py" "$out"
"$py" "$motion_exp/collect.py" "$out" motion B S T
for route in known combined; do
    "$py" "$motion_exp/collect.py" "$out" "$route" New1 New2
done
"$py" "$motion_exp/onset.py" "$out"
"$py" "$motion_exp/compare.py" "$out"
