#!/usr/bin/env bash
# Same joined skeleton, without binary output, duplicate pose stream or parallel audits.
source "$(dirname "$0")/env.sh"
out=$(realpath -e "$1")
shift
for body in "$@"; do
    d=$out/$body
    dst=$d/timing
    pack=$d/fit/package
    "$py" -I -B "$dressing/restore.py" "$pack" "$dst"
    "$py" "$transfer/plan.py" "$pack" "$dst" "$body"
    cat >"$dst/main/plan.txt" <<PLAN
W09_W21_fast0 W09_W21 whole full all base 390 4 4 1 1 0 3 0 999
W09_W44_fast0 W09_W44 whole full all base 390 4 4 1 1 0 3 0 999
PLAN
    cmp "$d/live/main/motion/$body.bin" "$dst/main/motion/$body.bin"
    python3 "$cost/watch.py" "$d/timing.host.csv" "$cost/editor.sh" "$dst" "$pack"
done
