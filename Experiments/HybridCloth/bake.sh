#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
out=Artifacts/HybridCloth/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Anny_A_Teagan_pose_cache
echo "$out"
mkdir -p "$out"
cp Experiments/HybridCloth/{cache.py,series.md,bake.sh} Experiments/StockCloth/body.py "$out"
(cd "$1"; sha256sum --quiet -c SHA256SUMS)
sha256sum "$1"/{32,34,skeleton}.npz "$1/scenario.csv" "$2/topology.npz" >"$out/inputs.sha256"
run_blender(){
    timeout -k 4 300 "${BLENDER:-blender}" -b --factory-startup -t 2 -noaudio --python-exit-code 1 -P "$out/$1.py" \
       --python-expr 'import os,sys;sys.stdout.flush();sys.stderr.flush();os._exit(0)' -- "${@:2}" >"$out/$1.log" 2>&1
}
run_blender cache "$1" "$2" "$out" "${3:-raw}"
run_blender body "$out" "$out"
(cd "$out";sha256sum * >SHA256SUMS)
