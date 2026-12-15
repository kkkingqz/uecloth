#!/usr/bin/env bash
# One physics series per call. Use a fresh results directory per study.
set -euo pipefail
cd "$(dirname "$0")/.."
out=$(realpath "${1:?results root}")
group=${2:?gravity, repeat, joint, joint10 or confirm}
grid=$(realpath Artifacts/FittedShirt/2026-12-14_18-22-30Z_*)
base=$(realpath Artifacts/FittedShirt/2026-12-14_19-36-05Z_*)
cuff=$(cat Artifacts/SkinVolume/2026-12-14_19-51-59Z_*/base.txt)
args='-TRPTissueProbe -TRPMassFloor=.00000001 -TRPSkinDensity=.7 -TRPLayerOrder=1 -TRPShirtFriction=.25 -TRPShirtCarry=.12 -TRPTraceMotionLimit -TRPGravity -TRPGravityStart=60 -TRPGravityRamp=30 -TRPStaticFit'
mkdir "$out/$group"
out="$out/$group"
case "$group" in
gravity)
    grid=$(realpath Artifacts/FittedShirt/2026-12-15_06-38-06Z_*)
    for i in 0 1 2 3; do
        echo "Mask$i-A-100-length10 $args -TRPGravityMask=$i" >"$out/Load$i.txt"
    done ;;
repeat)
    for b in A C E; do
        for i in 1 2 3 4 5; do
            echo "Run$i-$b-100-sport $args"
        done >"$out/Figure$b.txt"
    done ;;
confirm)
    for b in A C E; do
        for i in 2 3 4 5; do
            echo "Check$i-$b-100-sport $args -TRPSweepMM=.5 -TRPSweepRefine"
        done >"$out/Figure$b.txt"
    done ;;
joint|joint10)
    bodies=(A C E)
    material=sport
    if [[ $group == joint10 ]]; then
        grid=$(realpath Artifacts/FittedShirt/2026-12-15_06-38-06Z_*)
        bodies=(A B)
        material=length10
    fi
    for b in "${bodies[@]}"; do
        for mode in Fixed Yield Spread; do
            extra=''
            if [[ $mode != Fixed ]]; then extra='-TRPSweepSkin';fi
            if [[ $mode == Spread ]]; then extra+=' -TRPSweepSpread';fi
            echo "$mode-$b-100-$material $args -TRPSweepMM=.5 -TRPSweepRefine $extra"
        done >"$out/Figure$b.txt"
    done ;;
*) exit 2 ;;
esac
jobs=()
for batch in "$out"/*.txt; do
    label=$(basename "$batch" .txt)
    TRP_STUDY_NAME="Anny_${group}_$label" ./Automation/combined-study.sh "$grid" "$base" "$cuff" <"$batch" >"$out/$label.path" 2>"$out/$label.err" &
    jobs+=("$!")
    sleep 1
done
for job in "${jobs[@]}"; do wait "$job" || true; done
for batch in "$out"/*.txt; do
    root=$(cat "${batch%.txt}.path")
    cmp "$batch" "$root/inputs.txt"
    while read -r name rest;do
        log=$root/$name/run.log
        if grep -q 'TRP_SHIRT_LIMIT unresolved' "$log"; then
            grep -qx "$name" "$root/failed.txt"
        else
            grep -q TRP_WHOLE_COMPLETE "$log"
            (cd "$root/$name";sha256sum --quiet -c SHA256SUMS)
        fi
    done <"$batch"
done
