#!/usr/bin/env bash
# Execute in an editor workspace with the P1 and external trajectories available.
set -euo pipefail
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
base=$(realpath "${1:-$PWD/Artifacts/BakedWardrobe}")
dest=$(trp_result_directory "$PWD/Artifacts/BakedWardrobe" P1_6_Tee_A01_External_Caches_UE)
echo "$dest"
exec > "$dest/run.log" 2>&1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
module="$PWD/Experiments/BakedWardrobe/CacheReplay"
py="$PWD/.venv-anny/bin/python"
date -u
g++ -shared -std=c++17 -fPIC -O3 -fopenmp -IAutomation -IExperiments/GarmentRelease \
    "$module/../SideFX/PatternShowcase/pairs.cpp" -o "$dest/pairs.so"
"$py" -u "$module/cache.py" "$base" "$dest"
"$module/../Tee/editor.sh" "$dest"
"$py" -u "$module/verify.py" "$base" "$dest"
(cd "$dest" && sha256sum poses.bin readback.bin index.json comparison.csv frames.csv >SHA256SUMS)
date -u
