#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
out=$(realpath "$1")
series=$(realpath "$2")
reference=$(realpath "$3")
base=$(realpath "$4")
cuff=$(realpath "$5")
size=$6
hold=$7
shift 7
[[ $size =~ ^(100|116)$ && $hold =~ ^[0-9]+$ ]]
pids=()
for mode in "$@";do
    case "$mode" in
        Shoulder) opts="-TRPShoulderMode=3" ;;
        Torso) opts="-TRPReinforce=1" ;;
        Sleeve) opts="-TRPReinforce=2" ;;
        Both) opts="-TRPReinforce=3" ;;
        Wrist) opts="-TRPReinforce=4" ;;
        Control|Short|Open) opts="" ;;
        *) exit 2 ;;
    esac
    id=$mode-$size-$hold
    [[ ! -e "$out/$id.path" ]]
    sed -n "/^Hold-A-$size-sport /{s/-TRPHoldFrames=300/-TRPHoldFrames=$hold/;s/$/ $opts/p;}" "$reference/ContactExtra.txt" >"$out/$id.txt"
    [[ $(wc -l <"$out/$id.txt") == 1 ]]
    TRP_STUDY_NAME="Anny_A_Shirt_$id" ./Automation/combined-study.sh "$series/grid" "$base" "$cuff" \
        <"$out/$id.txt" >"$out/$id.path" 2>"$out/$id.log" &
    pids+=($!)
done
status=0
for pid in "${pids[@]}";do wait "$pid" || status=1;done
exit "$status"
