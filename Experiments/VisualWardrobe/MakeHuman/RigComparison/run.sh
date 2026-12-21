#!/usr/bin/env bash
# Run from the repository root with the 2403 profiles and the original 2401 comparison archived.
source "$(dirname "$0")/env.sh"
out=$(realpath "$(trp_result_directory "$root" MakeHuman104_Pre_V11_Rig_Comparison)")
echo "$out"
git rev-parse HEAD >"$out/base"
g++ -std=c++17 -shared -O3 -fPIC -fopenmp -IAutomation -IExperiments/GarmentRelease \
    -IExperiments/BakedWardrobe/SideFX/AdaptiveCore "$trial/location.cpp" -o "$out/location.so" >"$out/location-build.log" 2>&1
for body in S T B; do
    mkdir "$out/$body"
    cp -a --reflink=auto "Artifacts/wardrobe104/$body/fit" "$out/$body/"
    "$transfer/live.sh" "$out" "$body" >"$out/$body/live.log" 2>&1
    "$transfer/audit.sh" "$out" "$body"
    "$py" "$transfer/front.py" "$out" "$body" >"$out/$body/front.log" 2>&1
    "$py" "$trial/kinematics.py" "$out" "$archive" "$body" "old$body" >>"$out/tracking.log" 2>&1
    "$py" "$trial/locate.py" "$out" "$body" >"$out/$body/location.log" 2>&1
done
"$py" "$trial/channels.py" "$out" Artifacts/makehuman104
"$py" "$transfer/results.py" "$out" >"$out/results.log" 2>&1
"$strap/compile.sh" "$out" >"$out/compile.log" 2>&1
"$py" "$transfer/residual.py" "$out" >"$out/residual.log" 2>&1
"$trial/arm.sh" "$out" >"$out/arm.log" 2>&1
"$trial/check_arm.sh" "$out" S_25 S_50 T_50 S_0
"$trial/stand.sh" "$out"
g++ -std=c++17 -shared -O3 -fPIC -fopenmp -IAutomation -IExperiments/GarmentRelease -IExperiments/BakedWardrobe/SideFX/AdaptiveCore "$trial/skin_events.cpp" -o "$out/skin_events.so"
"$py" "$trial/skin_events.py" "$out"
"$py" "$trial/rig_results.py" "$out" "$archive"
"$py" "$trial/verify.py" "$out" "$archive" >"$out/verify.log" 2>&1
"$trial/manifest.sh" "$out"
