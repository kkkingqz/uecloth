#!/usr/bin/env bash
# From the matrix directory, after starting solve.sh and export.sh.
set -eo pipefail
matrix=$(cd "$(dirname "$0")" && pwd)
for key in B T;do
    while [[ $(find "$key" -name bake.ok |wc -l) != 15 ]];do sleep 60;done
    echo "$(date -u +%FT%TZ) Processing $key"
    "$matrix/ue.sh" "$key"
done
"$matrix/ue.sh" S
mod=$(dirname "$matrix")
repo=$(cd "$mod/../../.." && pwd)
export PYTHONPATH="$PWD/S/libs:$mod:$mod/Wardrobe" OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
"$repo/.venv-anny/bin/python" "$matrix/results.py" "$PWD"
echo "$(date -u +%FT%TZ) Complete"
