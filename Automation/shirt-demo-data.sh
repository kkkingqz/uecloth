#!/usr/bin/env bash
# Use the same four cuts on every figure. Preflight coordinates may differ.
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/result-directory.sh
grid=$(realpath "${1:?Specify the completed shirt-grid.sh directory}")
out=$(trp_result_directory "$PWD/Artifacts/FittedShirt" "Stage_A_Anny_A_to_E_Four_Sport_Sizes")
echo "$out"
exec > "$out/prepare.log" 2>&1
(cd "$grid"; sha256sum --quiet -c SHA256SUMS)
echo "$grid" > "$out/grid.txt"
mkdir "$out/Shirts"
for width in 94 100 108 116; do
    cp "$grid/A/width-$width/rest2d.bin" "$out/Shirts/width-$width.bin"
done
for body in A B C D E; do
    base="$grid/$body/width-100"
    src=$(cat "$base/input.txt")
    (cd "$src"; sha256sum --quiet -c SHA256SUMS)
    test "$(cat "$src/profile.txt")" = "$body"
    trial="$out/Prepare-$body"
    dest="$out/Shirts/$body"
    mkdir "$trial" "$dest"
    cp "$base"/{input.txt,whole.bin,rig.npz,shirt.npz} "$trial/"
    .venv-anny/bin/python Automation/shirt-motion-map.py "$trial" 5
    .venv-anny/bin/python Automation/body-stiffness.py "$trial"
    cp "$src"/{Anny.trp,links.bin} "$dest/"
    cp "$base"/{shirt.bin,former.bin,rig.bin} "$dest/"
    cp "$trial"/{display.bin,regions.bin,regions.txt,whole.bin,sleeves.bin} "$dest/"
    for width in 94 100 108 116; do
        cut="$grid/$body/width-$width"
        cmp "$cut/rest2d.bin" "$out/Shirts/width-$width.bin"
        for file in former.bin shirt.bin whole.bin; do cmp "$cut/$file" "$base/$file";done
        cp "$cut/sport/fit.bin" "$dest/fit-width-$width.bin"
    done
    .venv-anny/bin/python - "$src" "$base" "$dest" <<'PY'
from pathlib import Path
import json,sys,numpy as np
src,cut,dest=map(Path,sys.argv[1:])
assert np.load(src/'topology.npz')['labels'].tolist().index('spine02')==44
tapes=json.loads((cut/'sport/fit.json').read_text())['tapes']
(dest/'measurements.txt').write_text(' '.join(f"{tapes[k]['body_cm']:.1f}" for k in ['chest','waist'])+'\n')
# The rig has the same skeleton and motion. The embedded flat garment
# coordinates in this file are overridden by the selected width at runtime.
raw=(cut/'rig.bin').read_bytes()
offset=12+8*13348*9
for peer in cut.parent.glob('width-*'):
    other=(peer/'rig.bin').read_bytes()
    assert raw[:offset]==other[:offset] and raw[offset+5260*24:]==other[offset+5260*24:]
PY
done
(cd "$out/Shirts"; sha256sum width-*.bin ?/* > SHA256SUMS)
