#!/usr/bin/env bash
# Run from the project root with the completed P0, P1, P1.1 directories.
set -euo pipefail
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
p=$(realpath "${1:?P0}")
a=$(realpath "${2:?P1}")
o=$(realpath "${3:?P1.1}")
z=$(trp_result_directory "$PWD/Artifacts/BakedWardrobe" P1_2_Tee_A01_Stretch_And_Motion)
echo "$z"
exec >"$z/run.log" 2>&1
trap 'echo "Failure on line $LINENO" >&2' ERR
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
b=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
t=Experiments/BakedWardrobe/Tee
w=Experiments/BakedWardrobe/Slide
f=Experiments/BakedWardrobe/Refine
export PYTHONPATH="$PWD/$w:$PWD/$t"
py=.venv-anny/bin/python
blender=("$b" -b -t 2 --factory-startup --python-exit-code 1 -P)
printf '%s\n' "$p" "$a" "$o" > "$z/source.txt"
(cd "$p" && sha256sum --quiet -c inputs.sha256)
"$w/build.sh" "$z"
prepare_body() {
    local k=$1 label
    "$py" "$f/probe.py" "$p" "$a" "$o" "$z" "$k"
    "${blender[@]}" "$f/contact.py" -- "$p" "$a" "$o" "$z" "$k"
    "$py" "$f/fit.py" "$p" "$a" "$o" "$z" "$k"
    for label in fixed smooth extra local weave; do
        "$py" "$f/bake.py" "$p" "$a" "$o" "$z" "$k" "$label"
    done
}
check_body() {
    local k=$1 label
    for label in extra local compact fixed smooth mix weave filtered joint center; do
        "$py" "$f/audit.py" "$p" "$a" "$o" "$z" "$k" "$label"
    done
    "$py" "$f/compare.py" "$p" "$a" "$o" "$z" "$k"
    "$py" "$f/combine.py" "$p" "$a" "$z" "$k"
    "$py" "$f/isolate.py" "$p" "$a" "$z" "$k"
    "${blender[@]}" "$f/coverage.py" -- "$p" "$a" "$z" "$k"
}
three_bodies() {
    local task=$1 k pid failed=0
    local jobs=()
    for k in B S T; do
        "$task" "$k" >"$z/${k}_$task.log" 2>&1 &
        jobs+=("$!")
    done
    for pid in "${jobs[@]}"; do wait "$pid" || failed=1; done
    (( failed == 0 ))
}
three_bodies prepare_body
for label in extra local compact fixed smooth mix weave filtered joint center; do
    if [[ $label == joint || $label == center ]]; then
        for k in B S T; do
            "$py" "$f/joint.py" "$p" "$a" "$z" "$k" "$label"
        done
    fi
    "$py" "$f/fixture.py" "$p" "$a" "$o" "$z" "$label"
    "$t/editor.sh" "$z/$label"
done
three_bodies check_body
"$py" "$f/report.py" "$o" "$z"
"$f/archive.sh" "$z"
