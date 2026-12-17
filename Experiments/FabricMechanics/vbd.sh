#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
source Automation/result-directory.sh
d=Experiments/FabricMechanics
py=.venv-newton/bin/python
export OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=1
src=$(realpath "${1:-Artifacts/GarmentArchitecture/2026-12-15_13-11-40Z_Anny_A_Elbow_T2_Smoothing_Neckline_Newton_B03/newton}")
for f in B03_A_sport.npz B03_A_sport.raw manifest.json ../A-sport-Newton-hits.txt ../arm/{sport-T0.csv,sport-T0.f32,close.npz}; do
    test -r "$src/$f" || { echo "Missing $src/$f" >&2; exit 2; }
done
out=$(trp_result_directory "$PWD/Artifacts/FabricMechanics" Fabric01_8_4_Newton_VBD_B03_Surface_DAT_Reaction)
echo "$out"
mkdir "$out/main" "$out/repeat"
git rev-parse HEAD >"$out/head"
sha256sum "$d"/vbd* "$d/cloth_exchange.py" Automation/{newton-cuff.py,triangle-pairs.h} \
    "$src"/{B03_A_sport.npz,B03_A_sport.raw,manifest.json,../A-sport-Newton-hits.txt,../arm/{sport-T0.csv,sport-T0.f32,close.npz}} >"$out/sources.sha256"
nvidia-smi --query-gpu=name,driver_version --format=csv >"$out/gpu.csv"
g++ -O3 -std=c++17 -fopenmp -IAutomation "$d/vbd_hits.cpp" -o "$out/hits" >"$out/compiler.log" 2>&1
"$py" -u "$d/vbd_load.py" "$out/main" >"$out/load.log" 2>&1
"$py" -u "$d/vbd_run.py" "$src" "$out/main" 600 \
    {legacy,vertex,full,dat}-{240,480} vertex_log-240 {full_log,dat_log}-{240,480} legacy-burst >"$out/main.log" 2>&1
"$py" -u "$d/vbd_run.py" "$src" "$out/main" 60 \
    restart_{legacy,vertex,full,dat,full_log,dat_log}-240 >"$out/restart.log" 2>&1
"$py" -u "$d/vbd_run.py" "$src" "$out/repeat" 600 legacy-burst legacy-480 full_log-240 >"$out/repeat.log" 2>&1
"$py" -u "$d/vbd_report.py" "$src" "$out" >"$out/analysis.log" 2>&1
flatpak run org.blender.Blender -b --factory-startup -t 3 --python-exit-code 1 \
    -P "$PWD/$d/vbd_bvh.py" -- "$src" "$out" >"$out/bvh.log" 2>&1
"$py" "$d/vbd_plot.py" "$out"
(cd "$out" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
