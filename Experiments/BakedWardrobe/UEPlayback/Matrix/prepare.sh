#!/usr/bin/env bash
set -eo pipefail
source "$(dirname "$0")/env.sh" "$1"
mkdir -p block{0,1,2}
ln -s "$SF70"/{rig.npz,surface.npz,Reserve.npz} "$S_DATA"/{Patterns,libs,pairs.so,preset.json} .
for block in 0 1; do
  (cd "block$block"; ln -s "$SF70/surface.npz" .; "$py" "$v/motion.py" "$block")
done
ln -s "$SF70/skirt_targets.npz" block2/targets.npz
cp "$S_DATA/block2/clips.json" block2/
for i in 0 1 2; do cmp "$S_DATA/block$i/clips.json" "block$i/clips.json"; done
PYTHONPATH="$PWD/libs" "$py" "$matrix/place_matrix.py" >placement.log
