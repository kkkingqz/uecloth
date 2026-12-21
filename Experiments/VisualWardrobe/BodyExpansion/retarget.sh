#!/usr/bin/env bash
# Reuse the original authored V06.4 sequence on one generated skeleton.
set -euo pipefail
cd "$(dirname "$0")/../../.."
out=$(realpath -e "$1")
body=$2
dst=$out/$body/gait
mkdir "$dst"
PYTHONDONTWRITEBYTECODE=1 .venv-anny/bin/python Experiments/VisualWardrobe/ProfileTransfer/editor_input.py "$out/body" "$dst/check" "$body"
cmp "$dst/check/bones.txt" Artifacts/makehuman104/gait/input/bones.txt
cp Artifacts/makehuman104/gait/input/motion.bin "$dst/check/"
cp Artifacts/makehuman104/gait/segments.csv "$dst/"
TRP_RETARGET=1 TRP_PROFILE_WEIGHT_BITS=16 Experiments/VisualWardrobe/BodyVariants/editor.sh "$dst/check"
test -s "$dst/check/$body/mesh.bin.motion"
