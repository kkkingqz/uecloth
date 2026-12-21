#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$(realpath -e "$1")
shift
for body in "$@"; do
    mkdir -p "$out/$body"
    dest=$out/$body/fit
    "$py" -u "$dressing/build_cache.py" "$dest" "$body" >"$out/$body/build.log" 2>&1
    "$py" -u "$dressing/build_cache.py" "$dest" "$body" >"$out/$body/reuse.log" 2>&1
done
