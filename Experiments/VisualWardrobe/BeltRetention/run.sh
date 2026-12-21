#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
source Automation/result-directory.sh
root=$PWD/Artifacts/VisualWardrobe
matrix=Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments
py=$PWD/.venv-anny/bin/python
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH="$PWD/$matrix/S/libs"

manifest() {
    "$py" "$here/summary.py" inputs | xargs -d '\n' sha256sum
    sha256sum "$matrix"/{B,S,T}/{preset.json,pairs.so,launcher-16/hython-trp} \
        Experiments/VisualWardrobe/BeltRetention/*.{cpp,sh,py,txt} \
        Experiments/BakedWardrobe/SideFX/{PatternShowcase/coupled.py,AdaptiveCore/audit.cpp} \
        Experiments/BakedWardrobe/UEPlayback/Matrix/sections.py Experiments/GarmentRelease/contacts.cpp Source/TRP/{TRP.cpp,Private/FittingRoom/WaistCheck.cpp}
}

finish() {
    local out=$1
    for dest in data repeat; do
        [[ $(find "$out/$dest" -maxdepth 1 -name '*.npz' | wc -l) == 27 ]]
        "$py" "$here/detail.py" "$out/$dest"
        "$py" "$here/girths.py" "$out/$dest"
    done
    (cd "$out/data"; sha256sum *.csv *.npz >../results.sha256)
    (cd "$out/repeat"; sha256sum --quiet -c ../results.sha256)
    "$py" "$here/summary.py" "$out"
    "$py" "$here/export.py" "$out/data" "$out/ue" >"$out/export.log"
    "$here/editor.sh" "$out/ue" >"$out/editor.log" 2>&1
    grep -Ff "$out/export.log" "$out/editor.log"
    mkdir "$out/truncated"
    head -c 600 "$out/ue/Belt_B_665.wb5" >"$out/truncated/short.wb5"
    if "$here/editor.sh" "$out/truncated" >"$out/invalid.log" 2>&1; then
        echo 'Truncated sample incorrectly accepted' >&2
        return 1
    fi
    grep -F 'TRP_WAIST_INVALID short.wb5' "$out/invalid.log"
    (
        cd "$out"
        sha256sum ue/*.wb5
        while read -r id body code rest; do
            sha256sum "$id/motion/$code/trajectory.npz"
        done <"$here/cases.txt"
    ) >"$out/states.sha256"
}

case ${1:-run} in
manifest) manifest ;;
finish) finish "$(realpath "$2")" ;;
run)
    out=$(trp_result_directory "$root" V05_Anny_L_Sliding_Belt_Support_and_Long_Motion)
    echo "$out"
    exec >"$out/run.log" 2>&1
    git rev-parse HEAD >"$out/base"
    manifest >"$out/inputs.sha256"
    "$here/compile.sh" "$out"
    while read -r id body code mode mm flags; do
        "$here/job.sh" "$out" "$id" "$body" "$code" "$mode" "$mm" "$flags" </dev/null >>"$out/launch.log" 2>&1
    done <"$here/cases.txt"
    "$here/analyse.sh" "$out" data
    "$here/analyse.sh" "$out" repeat
    finish "$out"
    sha256sum --quiet -c "$out/inputs.sha256"
    ;;
*) exit 2 ;;
esac
