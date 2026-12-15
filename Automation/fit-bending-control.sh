#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
out=$(realpath "${1:?directional study}")
base=$(realpath Artifacts/FittedShirt/2026-12-14_19-36-05Z_*)
cuff=$(cat Artifacts/SkinVolume/2026-12-14_19-51-59Z_*/base.txt)
for name in Chaos LargerChaos; do
    sed -n '1s/ -TRPHoldFrames=300/ -TRPHoldFrames=0 -TRPShirtSoftStart/p' "$out/$name.txt" >"$out/bending-$name.txt"
    TRP_STUDY_NAME="Anny_A_Directional_Bend_Ramp_$name" ./Automation/combined-study.sh "$out/grid" "$base" "$cuff" \
        <"$out/bending-$name.txt" >"$out/bending-$name.path" &
    ids+=($!)
done
status=0
for p in "${ids[@]}";do wait "$p" || status=1;done
exit "$status"
