#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$(realpath -e "$1")
mode=$2
dst=$out/$mode
exec 9<"$out"
flock 9
python3 "$cost/watch.py" quiet > "$out/$mode.before.log"
"$py" -I -B "$dressing/restore.py" "$cache" "$dst"
"$py" "$cost/plan.py" "$cache" "$dst" "$mode"
export TRP_W44_FRONT=soft
if [[ $mode == timing ]]; then export TRP_FRAME_TIMING=1; fi
python3 "$cost/watch.py" "$out/$mode.host.csv" "$cost/editor.sh" "$dst"
