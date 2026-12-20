#!/usr/bin/env bash
# Builds Anny_Body skin maps 4096 from the texture-kit-v1 body archive.
# Usage: KIT=/path/to/unpacked/TRP-Body-UV-v1 ./run.sh OUTDIR
# Needs Python 3 with numpy, scipy, numba, pillow, pygltflib.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=${1:?output directory}; mkdir -p "$out"
export KIT=${KIT:?set KIT to the unpacked TRP-Body-UV-v1 folder} WORK="$out/work"; mkdir -p "$WORK"
python3 "$here/bake.py" "$KIT/Meshes/Anny_S.glb" 4096 "$WORK/bake_S.npz"
(cd "$here" && python3 gen.py "$out/Anny_Body" "$WORK/bake_S.npz")
for f in S B T; do (cd "$here" && python3 preview.py "$out/Anny_Body" "$out/preview_$f" $f front); done
echo "$out"
