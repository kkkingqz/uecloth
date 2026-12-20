#!/usr/bin/env bash
# V01.1 captures. Run from any working directory on the research host.
set -euo pipefail
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
out=$(trp_result_directory "$PWD/Artifacts/VisualWardrobe" V01_1_Anny_B_S_T_Rest_Skeleton)
echo "$out"
exec >"$out/run.log" 2>&1
git rev-parse HEAD
base="${SF7_INPUTS:-$PWD/Artifacts/BakedWardrobe}"
matrix="$base/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments"
p0="$base/2026-12-17_09-43-46Z_P0_Anny_B_S_T_60Hz"
body=Experiments/VisualWardrobe/Body
p=Experiments/BakedWardrobe
py="$PWD/.venv-anny/bin/python"
blender=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 TRP_ARM_ROWS=49
"$py" "$p/export_bodies.py" "$out"
"$py" "$p/motions.py" "$out"
"$blender" -b --factory-startup -t 3 -noaudio --python-exit-code 1 -P "$p/surface.py" -- "$out" 1
"$py" "$body/generate.py" "$out" "$matrix"
g++ -std=c++17 -O3 -shared -fPIC -IAutomation -IExperiments/GarmentRelease \
    "$body/dense_pairs.cpp" -o "$out/dense_pairs.so"
export PYTHONPATH="$matrix/S/libs"
pids=()
for b in B S T; do
    nice -n 16 "$py" "$body/dense_motion.py" "$out" "$matrix" "$b" >"$out/dense-$b.log" 2>&1 &
    pids+=($!)
done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
if ((rc)); then exit "$rc"; fi
"$py" "$body/audit.py" "$out" "$p0"
"$py" "$body/influences.py" "$out"
(cd "$out" && sha256sum stencil.npz {B,S,T}/{*.npz,pairs.csv,dense_*.csv} summary/*.csv >SHA256SUMS)
for name in geometry skeletons bones motion influences; do
    diff -u "Docs/Reports/VisualWardrobe/V01/V01_1/$name.csv" "$out/summary/$name.csv"
done
echo "V01.1 results reproduced"
