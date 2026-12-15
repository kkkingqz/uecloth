#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
p=Experiments/HybridCloth
a=Artifacts/HybridCloth
cache=$1
source=$2
out=$a/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Anny_A_Chaos_combined_poses
echo "$out"
mkdir -p "$out"
cp "$source"/{32,34}.bin "$cache"/{skeleton.npz,scenario.csv} "$p"/{control.sh,series.md} "$out"
.venv-anny/bin/python - "$source" "$out" <<'PY'
import numpy as np,sys
from pathlib import Path
source,out=map(Path,sys.argv[1:])
a=np.load(source/'skeleton.npz')
b=np.load(out/'skeleton.npz')
for k in b.files:
    if k!='poses':assert np.array_equal(a[k],b[k])
track=(source/'skeleton.bin').read_bytes()
old=a['poses'].transpose(0,1,3,2).tobytes()
assert track.endswith(old)
(out/'skeleton.bin').write_bytes(track[:-len(old)]+b['poses'].transpose(0,1,3,2).tobytes())
PY
(cd "$out";sha256sum * >SHA256SUMS)
for size in 32 34;do
    result=$(CHECK_ASSET=1 Experiments/StockCloth/run.sh "$out" "$size" substeps)
    echo "$result"
    run=${result%%$'\n'*}
    "$p/measure.sh" "$cache" "$cache" "$run" &
    pids+=($!)
done
for pid in "${pids[@]}";do wait "$pid";done
