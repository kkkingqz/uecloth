#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
root=$PWD/Artifacts/VisualWardrobe
matrix=$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments
direct=${2:-$root/2026-12-20_15-38-51Z_V04_3_Anny_Mid_Wide_Deep_L_Vellum_Stand}
out=$(realpath "${1:?give run.sh output folder}")
export PYTHONPATH="$matrix/S/libs" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
grep -qx complete "$out/run.log"
mkdir "$out/review"
exec >"$out/review/run.log" 2>&1
sha256sum --quiet -c "$out/inputs.sha256"
sha256sum --quiet -c "$out/captures.sha256"
sha256sum "$here"/{review.sh,review.py,sections_cost.py} "$out"/{inputs,captures,results,states}.sha256 \
    "$root"/2026-12-20_10-29-11Z_V01_4_Anny_Profile_Transfer_Bounds/{Mid,Wide,Deep}/{dense,topology,neutral,controls,Reserve,stand}.npz \
    "$matrix"/S/{W09,W21,W30,W44,W49}.npz "$matrix"/S/pairs.so Docs/Reports/BakedWardrobe/SF7_Preset_347/SF7_Anny_S_347.json >"$out/review/inputs.sha256"
(cd "$out"; sha256sum --quiet -c states.sha256)
for n in primary repeat;do
    (cd "$out/$n"; sha256sum --quiet -c ../results.sha256)
    dest="$out/review/$n"
    "$PWD/.venv-anny/bin/python" "$here/sections_cost.py" "$matrix" "$direct" "$dest" "$out"
    python3 "$here/review.py" "$out" "$dest"
done
(cd "$out/review/primary"; sha256sum *.csv *.npz >../results.sha256)
(cd "$out/review/repeat"; sha256sum --quiet -c ../results.sha256)
sha256sum --quiet -c "$out/review/inputs.sha256"
echo complete
