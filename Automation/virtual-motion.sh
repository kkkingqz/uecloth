#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
out=$(realpath "${1:?output directory}")
series=$(realpath "${2:?directional fit directory}")
base=$(realpath Artifacts/FittedShirt/2026-12-14_19-36-05Z_*)
cuff=$(cat Artifacts/SkinVolume/2026-12-14_19-51-59Z_*/base.txt)
for src in Limited LargerLimited; do
    sed 's/$/ -TRPVirtualMM=1.5 -TRPGrain/' "$series/$src.txt" >"$out/Long$src.txt"
    TRP_STUDY_NAME="Anny_A_Virtual_Grain_Hold_Motion_$src" ./Automation/combined-study.sh "$series/grid" "$base" "$cuff" <"$out/Long$src.txt" >"$out/Long$src.path" 2>"$out/Long$src.log" &
done
wait
