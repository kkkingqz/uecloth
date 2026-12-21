#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$(realpath "$(trp_result_directory "$root" V09_6_6_Anny_B_L_Frame_Cost_and_Preparation)")
echo "$out"
git rev-parse HEAD >"$out/base"
g++ -shared -O3 -fPIC "$cost/volume.cpp" -o "$out/volume.so"
"$here/compile.sh" "$out" >"$out/compile.log" 2>&1
python3 "$cost/watch.py" quiet >"$out/bake.before.log"
"$cost/bake.sh" "$out"
for mode in reference compare timing; do
    "$cost/launch.sh" "$out" "$mode" >"$out/$mode.log" 2>&1
done
"$py" "$cost/costs.py" "$out" >"$out/costs.log"
"$py" "$cost/verify.py" "$cache" "$out" >"$out/verify.log" 2>&1
"$py" "$cost/quality.py" "$cache" "$out" >"$out/quality.log" 2>&1
"$py" "$cost/paired.py" "$cache" "$out" >"$out/paired.log" 2>&1
"$cost/manifest.sh" "$out"
