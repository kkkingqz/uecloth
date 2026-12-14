#!/usr/bin/env bash
# Prepare one of the archived Anny shapes without changing the source files.
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/result-directory.sh
src=$(realpath "$1")
id=$2
[[ $id =~ ^[A-E]$ ]] || exit 2
out=$(trp_result_directory "$PWD/Artifacts/FittedShirt" "Anny_${id}_Body_and_Rig_for_Standard_Sizes")
echo "$out"
(cd "$src"; sha256sum --quiet -c SHA256SUMS) >"$out/check.log" 2>&1
cp "$src/$id.npz" "$out/base.npz"
cp "$src/topology.npz" "$out/"
echo "$id" >"$out/profile.txt"
echo "$out" >"$out/input.txt"
.venv-anny/bin/python Automation/skin-zones.py "$out" "$out" >"$out/measure.log" 2>&1
.venv-anny/bin/python Automation/fit-model.py "$out" "$out/Anny.trp" "$out/Anny.zones" "$out/links.bin" >>"$out/measure.log" 2>&1
(cd "$out"; sha256sum base.npz topology.npz Anny.* links.bin profile.txt > SHA256SUMS)
