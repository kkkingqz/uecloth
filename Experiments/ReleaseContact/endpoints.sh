#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/../.."
source Experiments/GarmentOpening/paths.sh
d=$1
mkdir -p "$d/replay"
cut -d'|' -f1-3 "$d/cases.txt" >"$d/replay/cases.txt"
ln -sf "$d/console.log" "$d/selected.csv" "$d/replay/"
while IFS='|' read -r key m name variant;do
    for p in "$key.skin" "$name.csv" "$key.bin" "$name.bin";do ln -sf "$d/$p" "$d/replay/";done
done <"$d/cases.txt"
opening_blender Experiments/GarmentRelease/ends.py "$d/replay" "$d/ends" >"$d/ends.log" 2>&1
