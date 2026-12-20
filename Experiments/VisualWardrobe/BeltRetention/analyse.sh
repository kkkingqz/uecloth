#!/usr/bin/env bash
set -eu
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
out=$(realpath "$1")
dest=$2
matrix=$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments
py=$PWD/.venv-anny/bin/python
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH="$matrix/S/libs"
exec >"$out/$dest.log" 2>&1
"$py" "$here/archives.py" "$out" "$dest"
ids=()
while read -r id body code rest; do
    grep -q '"exit": 0' "$out/$id/motion/$code/exit.json"
    ids+=("$id")
done <"$here/cases.txt"
"$py" "$here/measure.py" "$out" "$dest" "${ids[@]}"
echo complete
