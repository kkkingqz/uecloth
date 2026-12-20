#!/usr/bin/env bash
# V01.2 editor import, repeatability, replay and coverage on the V01.1 captures.
set -euo pipefail
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
src=$(realpath "${1:-Artifacts/VisualWardrobe/2026-12-20_09-03-23Z_V01_1_Anny_B_S_T_Rest_Skeleton}")
out=$(trp_result_directory "$PWD/Artifacts/VisualWardrobe" V01_2_Anny_B_S_T_UE_Skinning)
echo "$out"
exec >"$out/run.log" 2>&1
git rev-parse HEAD >"$out/revision.txt"
git status --short >"$out/initial-tree.txt"
sha256sum "$src/SHA256SUMS" >"$out/source.sha256"
(cd "$src" && sha256sum --quiet -c SHA256SUMS)
base="${SF7_INPUTS:-$PWD/Artifacts/BakedWardrobe}"
export PYTHONPATH="$base/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
py="$PWD/.venv-anny/bin/python"
sk=Experiments/VisualWardrobe/BodyVariants
./Automation/build.sh >"$out/build.log" 2>&1
"$py" "$sk/export_variants.py" "$src" "$out"
"$sk/editor.sh" "$out" >"$out/editor.log" 2>&1
grep -F TRP_BODY_VARIANTS_COMPLETE "$out/editor.log"
mkdir "$out/repeat"
cp "$out"/{bones.txt,input.bin,mesh*.poses} "$out/repeat/"
"$sk/editor.sh" "$out/repeat" >"$out/repeat.log" 2>&1
grep -F TRP_BODY_VARIANTS_COMPLETE "$out/repeat.log"
for name in mesh{0,1,2}.bin{,.native} shared.bin; do
    cmp "$out/$name" "$out/repeat/$name"
done
./Automation/smoke.sh >"$out/smoke.log" 2>&1
g++ -O3 -shared -fPIC -std=c++17 "$sk/silhouette.cpp" -o "$out/silhouette.so"
pids=()
for b in B S T; do
    nice -n 16 "$py" "$sk/compare.py" "$src" "$out" "$b" >"$out/compare-$b.log" 2>&1 &
    pids+=($!)
done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
if ((rc)); then exit "$rc"; fi
"$py" "$sk/sf7.py" "$src" "$out"
"$py" "$sk/summarize.py" "$src" "$out"
(cd "$out" && sha256sum bones.txt *.poses *.bin *.native *.npz payload/*.npz *.csv costs.json summary/*.csv >SHA256SUMS &&
    sha256sum --quiet -c SHA256SUMS)
ref=Docs/Reports/VisualWardrobe/V01/V01_2
for name in native bind motion peaks sf7; do
    diff -u "$ref/$name.csv" "$out/summary/$name.csv"
done
diff -u <(cut -d, -f1-3 "$ref/costs.csv") <(cut -d, -f1-3 "$out/summary/costs.csv")
echo 'V01.2 results reproduced'
