#!/usr/bin/env bash
# Подготовить и проверить замену трёх фигур для каталога V09.5.
set -euo pipefail
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
umask 077
lab=Experiments/VisualWardrobe
g=$lab/CharacterGenerator
src=Artifacts/makehuman104
out=$(realpath "$(trp_result_directory Artifacts/VisualWardrobe Anny_BST_035)")
echo "$out"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2
unset PYTHONPATH
catalog=$(realpath -e "$src/play/catalog")
mkdir "$out/play"
ln -s "$catalog" "$out/play/catalog"
py=${TRP_SKIN_PYTHON:-Artifacts/skin-env/bin/python}
libs=Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs
PYTHONPATH="$libs" "${TRP_ANNY_PYTHON:-.venv-anny/bin/python}" "$g/bst.py" "$src" "$catalog" "$out" >"$out/body.log" 2>&1
TRP_PROFILE_WEIGHT_BITS=16 TRP_RETARGET=0 "$lab/BodyVariants/editor.sh" "$out/Editor" >"$out/editor.log" 2>&1
grep -q TRP_BODY_VARIANTS_COMPLETE "$out/editor.log"
if grep -Eq '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$out/editor.log"; then exit 1; fi
TRP_ANNY_BST="$out" "$lab/WardrobeSession/run.sh" "$out/play" mira >"$out/demo.log" 2>&1
"$py" "$g/check_bst.py" "$src" "$out" >"$out/check.log" 2>&1
cat "$out/check.log"
# Активировать весь комплект только после проверки, не меняя каталог и Content.
ln -s "$out" "$out/current"
mv -Tf "$out/current" Artifacts/VisualWardrobe/Anny_BST_035
