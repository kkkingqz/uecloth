#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
p=Experiments/BakedWardrobe
out="$3"
name="$4"
.venv-newton/bin/python -u "$p/Style3DTee/solve_style.py" "$1" "$out" "$name" "$5" >"$out/$name-$5.log" 2>&1
for ((i=0;i<${#5};i++)); do
    k="${5:i:1}"
    if [[ "$name" == 480-fine* ]]; then
        "$p/Style3DTee/dense_check.sh" "$1" "$2" "$out" "$k" "$name"
    else
        "$p/VBDTee/check.sh" "$1" "$2" "$out" "$k" "$name"
    fi
    .venv-anny/bin/python "$p/Style3DTee/samples.py" "$1" "$2" "$out" "$name" "$k" >"$out/$name/$k/sample.log" 2>&1
done
