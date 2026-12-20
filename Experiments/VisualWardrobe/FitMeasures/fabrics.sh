#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
root=$PWD/Artifacts/VisualWardrobe
matrix=$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments
patterns=$root/2026-12-20_15-01-35Z_V04_1_L_Pattern_Resources_and_Anny_Stand/primary
direct=${2:-$root/2026-12-20_15-38-51Z_V04_3_Anny_Mid_Wide_Deep_L_Vellum_Stand}
out=$(realpath "${1:?give run.sh output folder}")
export PYTHONPATH="$matrix/S/libs" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_THREAD_LIMIT=2
mat=Patterns/Womenswear/fabrics.json
grep -qx complete "$out/review/run.log"
mkdir "$out/fabrics"
exec >"$out/fabrics/run.log" 2>&1
sha256sum --quiet -c "$out/inputs.sha256"
sha256sum "$here"/fabrics.{sh,py} "$mat" >"$out/fabrics/inputs.sha256"
(cd "$out"; sha256sum --quiet -c states.sha256)
for n in primary repeat;do
    "$PWD/.venv-anny/bin/python" "$here/fabrics.py" "$out" "$direct" "$matrix" "$patterns" "$mat" "$out/fabrics/$n"
done
(cd "$out/fabrics/primary"; sha256sum *.csv *.npz >../results.sha256)
(cd "$out/fabrics/repeat"; sha256sum --quiet -c ../results.sha256)
sha256sum --quiet -c "$out/fabrics/inputs.sha256"
echo complete
