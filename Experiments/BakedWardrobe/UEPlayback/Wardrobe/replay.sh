#!/usr/bin/env bash
# Run from the checkout after generating M_SF7. Keep output out of Git.
set -euo pipefail
cd "$(dirname "$0")/../../../.."
source Automation/result-directory.sh
base="$PWD/Artifacts/BakedWardrobe"
mod="$PWD/Experiments/BakedWardrobe/UEPlayback"
w="$mod/Wardrobe"
m="$mod/Hybrid"
src="$base/2026-12-19_09-31-45Z_SF7_Anny_S_Five_Patterns_All_Motions"
p0="$base/2026-12-17_09-43-46Z_P0_Anny_B_S_T_60Hz"
py="$PWD/.venv-anny/bin/python"
export PYTHONPATH="$src/libs:$mod" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
out=$(trp_result_directory "$base" UE1_2_S_Five_Garments)
echo "$out"
exec >"$out/replay.log" 2>&1
./Automation/build.sh >"$out/build.log" 2>&1
./Automation/smoke.sh >"$out/smoke.log" 2>&1
for lib in "$m/gaps" "$w/compare"; do
    g++ -shared -std=c++17 -fPIC -O3 -fopenmp -IAutomation -IExperiments/GarmentRelease "$lib.cpp" -o "$out/$(basename "$lib").so"
done
mkdir "$out/contact" "$out/original" "$out/W09"
ln -s "$out/gaps.so" "$out/contact/gaps.so"
"$py" "$w/measure.py" "$src" "$out"
cp "$out"/*_median.npy "$out/contact/"
"$py" "$w/catalog.py" "$src" "$p0" "$out/Room"
"$py" "$w/contact_map.py" "$src" "$p0" "$out" W21 W30 W44
for item in W09 W21 W30 W44 W49; do
    "$py" -c 'from verify import verify; from pathlib import Path; import sys; verify(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])' "$src" "$out/Room/$item" "$item"
    dest="$out/original/$item"
    log="$dest/log"
    if [[ $item = W09 ]]; then
        dest="$out/W09"
        log="$out/check09.log"
    else
        mkdir "$dest"
    fi
    "$mod/editor.sh" "$out/Room" check "-TRPGarment=$item" "-TRPSkirtExport=$dest" >"$log" 2>&1
    grep 'TRP_WARDROBE_SWITCH_OK 5' "$log"
    "$mod/editor.sh" "$out/Room" capture "$out/ref_$item" "-TRPGarment=$item" >"$out/ref_$item.log" 2>&1
    grep 'TRP_SURFACE_CAPTURED' "$out/ref_$item.log"
    for path in "$out" "$out/contact"; do
        if [[ $item != W09 ]]; then
            "$m/run.sh" "$path/Room" "$path/$item" blend "-TRPGarment=$item"
            "$mod/editor.sh" "$path/Room" capture "$path/blend_$item" "-TRPGarment=$item" -TRPSkirt=blend >"$path/blend_$item.log" 2>&1
            grep 'TRP_SURFACE_CAPTURED' "$path/blend_$item.log"
        fi
        "$py" "$w/contacts.py" "$src" "$path" "$item"
        if [[ $item = W09 || $item = W49 ]]; then break; fi
    done
done
"$mod/editor.sh" "$out/contact/Room" check -TRPGarment=W09 >"$out/contact/check.log" 2>&1
grep 'TRP_WARDROBE_SWITCH_OK 5' "$out/contact/check.log"
"$py" "$w/report.py" "$src" "$out"
"$py" "$w/view.py" "$out" "$out/UE1_2_Anny_S.html"
