#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
dest=$(realpath "$1")
src=$(realpath "$2")
size=$3
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
for variant in Short Open;do
    out="$dest/$variant/grid"
    cut="$out/A/width-$size"
    mkdir -p "$cut/sport"
    cp "$src/A/width-$size"/{input.txt,whole.bin,pattern.json,fabrics.json,rig.bin,rig.npz,shirt.npz,arm-placement.npy} "$cut"
    python3 - "$cut/pattern.json" "$variant" <<'PY'
from pathlib import Path
import json,sys
p=Path(sys.argv[1])
spec=json.loads(p.read_text())
s=spec['sleeve']
if sys.argv[2]=='Short':s['shorten_cm']=4
else:s['half_circumference'][-1]+=2
p.write_text(json.dumps(spec,indent=2))
PY
    .venv-anny/bin/python Automation/shirt.py "$cut" "$size" --redraft
    cp "$cut"/{input.txt,pattern.json,fabrics.json,whole.bin,shirt.npz,shirt.bin} "$cut/sport"
    .venv-anny/bin/python Automation/shirt-fit.py "$cut/sport" sport "$dest/cut-tools"
    (cd "$out";sha256sum A/width-*/{pattern.json,shirt.npz,rig.bin,former.bin,shirt.bin,sport/fit.*} >SHA256SUMS)
done
