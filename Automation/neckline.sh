#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
out=$(realpath "$1")
series=$(realpath "$2")
base=$(realpath Artifacts/FittedShirt/2026-12-14_19-36-05Z_*)
cuff=$(cat Artifacts/SkinVolume/2026-12-14_19-51-59Z_*/base.txt)
pids=()
for mode in All Mid; do
    opts="-TRPGrain -TRPVirtualMM=1.5 -TRPNeckTrace"
    if [[ $mode == Mid ]]; then opts+=" -TRPMidpointsOnly"; fi
    for src in Limited LargerLimited; do
        sed -n "1s/ -TRPHoldFrames=300/ -TRPHoldFrames=0 $opts/p" "$series/$src.txt"
    done >"$out/$mode.txt"
    TRP_STUDY_NAME="Anny_A_Neckline_Phases_$mode" ./Automation/combined-study.sh "$series/grid" "$base" "$cuff" \
        <"$out/$mode.txt" >"$out/$mode.path" 2>"$out/$mode.log" &
    pids+=($!)
done
status=0
for pid in "${pids[@]}"; do wait "$pid" || status=1; done
exit "$status"
