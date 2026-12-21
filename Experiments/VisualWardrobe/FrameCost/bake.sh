#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$(realpath -e "$1")
for k in create reload; do
    python3 "$cost/watch.py" "$out/$k.host.csv" "$py" -u "$cost/preparation.py" "$out/prepared" "$cache" > "$out/$k.log" 2>&1
done
src=$root/2026-12-21_09-45-37Z_V09_6_5_Anny_B_L_W21_Straps_and_Hem/standard/W09_W21_joined/source.bin
python3 "$cost/watch.py" "$out/profile.host.csv" "$py" "$cost/profile_body.py" "$cache" "$src" >"$out/profile.log" 2>&1
