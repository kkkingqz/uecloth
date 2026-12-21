#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
folder=$(realpath -e "$1")
cache=$(realpath -e "$2")
dst=$folder/live
grep -qx "LogTemp: Display: V07_COMPLETE $(wc -l < "$dst/main/plan.txt")" "$dst/main/run.log"
grep -q 'hardware=1 timestamps=1 solver=CPU' "$dst/main/run.log"
"$here/compile.sh" "$folder"
TRP_JOBS=${TRP_JOBS:-5} "$py" "$motion_exp/geometry_check.py" "$folder" "$cache"
