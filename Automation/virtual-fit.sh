#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
out=$(realpath "${1:?output directory}")
series=$(realpath "${2:?directional fit directory}")
base=$(realpath Artifacts/FittedShirt/2026-12-14_19-36-05Z_*)
cuff=$(cat Artifacts/SkinVolume/2026-12-14_19-51-59Z_*/base.txt)
pids=()
for mode in Virtual Grain Both; do
    flags=""
    if [[ $mode != Grain ]]; then flags="-TRPVirtualMM=1.5"; fi
    if [[ $mode != Virtual ]]; then flags="$flags -TRPGrain"; fi
    for src in Limited LargerLimited; do
        sed -n "1s/ -TRPHoldFrames=300/ -TRPHoldFrames=0 $flags/p" "$series/$src.txt"
    done > "$out/$mode.txt"
    TRP_STUDY_NAME="Anny_A_Virtual_Grain_${mode}" ./Automation/combined-study.sh "$series/grid" "$base" "$cuff" <"$out/$mode.txt" >"$out/$mode.path" 2>"$out/$mode.log" &
    pids+=($!)
done
for pid in "${pids[@]}"; do wait "$pid" || echo "Study $pid stopped, inspect run.log" >&2; done
