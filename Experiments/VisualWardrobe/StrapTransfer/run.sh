#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$(realpath "$(trp_result_directory "$root" V09_6_5_Anny_B_L_W21_Straps_and_Hem)")
echo "$out"
git rev-parse HEAD >"$out/base"
"$strap/compile.sh" "$out" >"$out/compile.log" 2>&1
for mode in standard narrow guard confirm; do
    "$strap/launch.sh" "$out" "$mode" >"$out/$mode.log" 2>&1
    "$py" "$strap/check.py" "$cache" "$out/$mode" >"$out/check_$mode.log" 2>&1
    if [[ $mode == standard ]]; then
        "$py" "$strap/ceiling.py" "$cache" "$out/$mode" >"$out/ceiling.log" 2>&1
    fi
done
"$py" "$strap/results.py" "$out"
"$py" "$strap/locations.py" "$cache" "$out"
"$py" "$strap/chart.py" "$out"
"$strap/manifest.sh" "$out"
