#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
out=$(realpath "$1")
series=$(realpath "$2")
previous=$(realpath "$3")
shift 3
base=$(realpath Artifacts/FittedShirt/2026-12-14_19-36-05Z_*)
cuff=$(cat Artifacts/SkinVolume/2026-12-14_19-51-59Z_*/base.txt)
pids=()
for mode in "$@"; do
    case $mode in
        Reference) opts="" ;;
        Quarter) opts="-TRPProjectionGain=.25" ;;
        Position) opts="-TRPProjectionGain=0" ;;
        Bounded) opts="-TRPLimitProjectionSpeed" ;;
        Contact) opts="-TRPUseVirtualStart" ;;
        Accepted) opts="-TRPUseAcceptedStart" ;;
        AcceptedExtra) opts="-TRPUseAcceptedStart -TRPProjectionPasses=2560" ;;
        Repeat) opts="-TRPUseAcceptedStart -TRPProjectionPasses=2560" ;;
        Firm) opts="-TRPUseAcceptedStart -TRPProjectionPasses=2560 -TRPShirtEdge=.995" ;;
        ContactExtra) opts="-TRPUseVirtualStart -TRPProjectionPasses=2560" ;;
        Stiff100|Stiff116) opts="-TRPUseVirtualStart -TRPProjectionPasses=2560 -TRPShirtEdge=1" ;;
        *) exit 2 ;;
    esac
    for size in Limited LargerLimited; do
        if [[ $mode == Stiff116 && $size == Limited || $mode == Stiff100 && $size == LargerLimited ]]; then continue; fi
        if [[ $mode == Repeat && $size == LargerLimited ]]; then continue; fi
        sed -n "1s/$/ $opts/p" "$previous/Long$size.txt"
    done > "$out/$mode.txt"
    TRP_STUDY_NAME="Anny_A_Weighted_Shirt_$mode" ./Automation/combined-study.sh "$series/grid" "$base" "$cuff" \
        <"$out/$mode.txt" >"$out/$mode.path" 2>"$out/$mode.log" &
    pids+=($!)
done
status=0
for pid in "${pids[@]}"; do wait "$pid" || status=1; done
exit "$status"
