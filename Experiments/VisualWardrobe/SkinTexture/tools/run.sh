#!/usr/bin/env bash
# Builds Anny_Body skin maps from the texture-kit-v1 body archive.
# Usage: KIT=/path/to/unpacked/TRP-Body-UV-v1 ./run.sh OUTDIR [SIZE=8192]
# Needs Python 3 with numpy, scipy, numba, pillow, pygltflib. About 10 GB RAM at 8192.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=${1:?output directory}; size=${2:-8192}; mkdir -p "$out"
export KIT=${KIT:?set KIT to the unpacked TRP-Body-UV-v1 folder}
python3 "$here/bake.py" "$KIT/Meshes/Anny_S.glb" "$size" "$out/bake"
(cd "$here" && python3 gen.py "$out/Anny_Body" "$out/bake" 1024)
python3 "$here/downsample.py" "$out/Anny_Body" "$out/4096/Anny_Body" 4096
rm -rf "$out/bake"
echo "$out"
