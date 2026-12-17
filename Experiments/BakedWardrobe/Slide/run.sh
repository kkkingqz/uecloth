#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
p=$(realpath "${1:?Pass the P0 directory}")
a=$(realpath "${2:?Pass the P1 directory for that P0}")
out=$(trp_result_directory "$PWD/Artifacts/BakedWardrobe" P1_1_Tee_Sleeve_Side_Hem)
echo "$out"
exec >"$out/run.log" 2>&1
trap 'echo "Failure on line $LINENO" >&2' ERR
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
b=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
t=Experiments/BakedWardrobe/Tee
w=Experiments/BakedWardrobe/Slide
py=.venv-anny/bin/python
blender=("$b" -b -t 3 --factory-startup --python-exit-code 1 -P)
printf '%s\n' "$p" "$a" > "$out/source.txt"
(cd "$p" && sha256sum --quiet -c inputs.sha256)
"$w/build.sh" "$out"
prepare_body() {
    local k=$1 mode
    for mode in free sleeve hem both; do
        "${blender[@]}" "$w/guide.py" -- "$p" "$a" "$out" "$k" "$mode" 0 >"$out/${k}_$mode.log" 2>&1 || return 1
    done
    "$py" "$w/shape.py" "$p" "$a" "$out" "$k" 0 unforced || return 1
    "$py" "$w/shape.py" "$p" "$a" "$out" "$k" 0 raise || return 1
    "$py" "$w/shape.py" "$p" "$a" "$out" "$k" 38 raise || return 1
    "$py" "$w/turn.py" "$p" "$a" "$out" "$k"
}
jobs=()
for k in B S T; do
    mkdir -p "$out/baseline/$k"
    cp "$a/local42/$k/"{input.bin,readback.sha256} "$out/baseline/$k/"
    prepare_body "$k" >"$out/${k}_prepare.log" 2>&1 &
    jobs+=("$!")
done
failed=0
for pid in "${jobs[@]}"; do wait "$pid" || failed=1; done
(( failed == 0 ))
"$t/editor.sh" "$out/baseline"
for k in B S T; do (cd "$out/baseline/$k" && sha256sum -c readback.sha256); done
for order in raise turn; do
    "$py" "$w/pack.py" "$p" "$a" "$out" "$order"
    "$t/editor.sh" "$out/$order"
done
"${blender[@]}" "$w/openings.py" -- "$p" "$a" "$out"
for k in B S T; do
    "$py" "$w/readback.py" "$p" "$a" "$out" "$k"
    "$py" "$w/reduce.py" "$p" "$a" "$out" "$k"
done
"$py" "$w/report.py" "$out"
"$py" "$w/regions.py" "$p" "$a" "$out"
"$w/archive.sh" "$out"
