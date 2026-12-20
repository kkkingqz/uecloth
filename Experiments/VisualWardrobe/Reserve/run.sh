#!/usr/bin/env bash
# V01.3 uses the body and actual editor weights captured in V01.1 and V01.2.
set -euo pipefail
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
base="${SF7_INPUTS:-$PWD/Artifacts/BakedWardrobe}"
vw="$PWD/Artifacts/VisualWardrobe"
export P0=$(realpath "${1:-$vw/2026-12-20_09-03-23Z_V01_1_Anny_B_S_T_Rest_Skeleton}")
ue=$(realpath "${2:-$vw/2026-12-20_09-41-22Z_V01_2_Anny_B_S_T_UE_Skinning}")
export SF70="$base/2026-12-17_16-43-38Z_SF7_0_Anny_S_Full_Body_Inner_Surface"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=8
export HOUDINI_MAXTHREADS=12
py="$PWD/.venv-anny/bin/python"
res="$PWD/Experiments/VisualWardrobe/Reserve"
a="$PWD/Experiments/BakedWardrobe/SideFX/AdaptiveCore"
out=$(trp_result_directory "$vw" V01_3_Anny_B_S_T_Adaptive_Reserve)
echo "$out"
exec >"$out/run.log" 2>&1
git rev-parse HEAD >"$out/revision.txt"
git status --short >"$out/initial-tree.txt"
sha256sum "$P0/SHA256SUMS" "$ue/SHA256SUMS" "$SF70/rig.npz" > "$out/inputs.sha256"
for src in "$P0" "$ue"; do (cd "$src" && sha256sum --quiet -c SHA256SUMS); done
for file in "$a/audit.cpp" "$res/clearance.cpp"; do
    output=audit
    if [[ "$file" == "$res/clearance.cpp" ]]; then output=check; fi
    g++ -O3 -std=c++17 -shared -fopenmp -fPIC -IAutomation -IExperiments/GarmentRelease -I"$a" \
        "$file" -o "$out/$output.so"
done
g++ -O3 -std=c++17 -shared -fPIC -IAutomation -IExperiments/GarmentRelease "$res/../Body/dense_pairs.cpp" -o "$out/pairs.so"
cd "$out"
unset PYTHONPATH
"$HOME/bin/sidefx/hython-trp" "$a/generate.py" S B T >generate.log 2>&1
export PYTHONPATH="$base/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs"
for b in S B T; do
    PYTHONPATH="$a:$PYTHONPATH" "$py" -c 'import validate,sys;validate.bind(sys.argv[1],True)' "$b" >"bind-$b.log" 2>&1
    "$py" "$a/fit.py" "$b" >"fit-$b.log" 2>&1
done
"$py" "$res/prepare_maps.py" S B T >maps.log 2>&1
"$py" "$res/package.py" "$P0" "$ue" S B T
"$py" "$res/replay.py" "$P0" "$ue" S B T
for batch in 'sf7 ue ue_knees' 'ue_skin ue_all combined'; do
    pids=()
    for mode in $batch; do
        for b in S B T; do
            nice -n 16 "$py" "$res/motion.py" "$P0" "$ue" "$out" "$b" "$mode" >"motion-$mode-$b.log" 2>&1 &
            pids+=($!)
        done
    done
    rc=0
    for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
    if ((rc)); then exit "$rc"; fi
done
for b in S B T; do
    for gain in 1 .7; do "$py" "$res/elbow.py" "$P0" "$ue" "$out" "$b" "$gain" --probe; done
    "$py" "$res/elbow.py" "$P0" "$ue" "$out" "$b" .94
done
"$py" "$res/report.py" S B T
"$py" "$res/remaining.py" "$P0" "$ue" S B T
sha256sum inputs.sha256 ?/*.npz ?/*.csv summary/*.csv >SHA256SUMS
sha256sum --quiet -c SHA256SUMS
