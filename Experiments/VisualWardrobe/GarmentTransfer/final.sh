#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
out=$(realpath "${1:?main result directory required}")
cd "$here/../../.."
root="$PWD/Artifacts/VisualWardrobe"
matrix="$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments"
patterns="$root/2026-12-20_15-01-35Z_V04_1_L_Pattern_Resources_and_Anny_Stand/primary"
rigs="$root/2026-12-20_11-14-09Z_V02_1_Bare_B_S_T_Gravity_and_Inertia"
basis="$root/2026-12-20_11-44-14Z_V02_2_Orientation_Response_Analysis"
export PYTHONPATH="$matrix/S/libs" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_THREAD_LIMIT=2
mkdir "$out/final"
exec >"$out/final/run.log" 2>&1
sha256sum "$here"/{report.py,result.py,final.sh} "$out"/interiors/results.sha256 > "$out/final/inputs.sha256"
for path in "$out" "$out/anchors" "$out/interiors"; do
    sha256sum --quiet -c "$path/inputs.sha256"
    (cd "$path/primary"; sha256sum --quiet -c ../results.sha256)
done
for name in primary repeat; do
    mkdir "$out/final/$name"
    time "$PWD/.venv-anny/bin/python" "$here/result.py" "$out" "$patterns" "$matrix" "$rigs" "$basis" \
        Patterns/Womenswear/fabrics.json "$out/final/$name"
    python3 "$here/report.py" "$out" "$out/final/$name"
done
(cd "$out/final/primary"; sha256sum *.csv *.npz >../results.sha256)
(cd "$out/final/repeat"; sha256sum --quiet -c ../results.sha256)
sha256sum --quiet -c "$out/final/inputs.sha256"
echo complete
