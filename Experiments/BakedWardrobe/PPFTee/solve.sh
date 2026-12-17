#!/usr/bin/env bash
set -euo pipefail
ulimit -c 0
P=$(realpath "$1")
out=$(realpath "$2")
k=$3
variant=$4
lib="$P/native"
bin="$P/driver/target/release/ppf-contact-solver"
d="$out/$variant/$k"
mkdir -p "$d"
[[ ! -e "$d/session" ]]
tag="trp13_${k}_${variant}_$(date +%s)_$$"
CARGO_TARGET_DIR="$lib/target/cuda" "$lib/ppf-contact-solver" python "$PWD/Experiments/BakedWardrobe/PPFTee/export_tee.py" "$out" "$k" "$variant" "$tag" >"$d/export.log" 2>&1
session=$(awk -v tag="$tag" '$1=="TRP_EXPORT" && $2==tag {print $3}' "$d/export.log")
test -f "$session/bin/tri.bin"
mkdir "$d/session"
cp -a "$session/bin" "$session/"*.toml "$d/session/"
cd "$d/session"
start=$(date +%s)
rc=0
timeout -k 10 "${MAX_SECONDS:-420}" "$bin" --path "$d/session" --output "$d/run" > "$d/solver.log" 2>&1 || rc=$?
echo "$rc $(($(date +%s)-start))" > "$d/status"
echo "$k $variant $(cat "$d/status")"
