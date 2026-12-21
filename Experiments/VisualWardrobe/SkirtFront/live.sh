#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$(realpath -e "$1")
for key in fast route; do
    dst=$out/$key
    "$py" -I -B "$dressing/restore.py" "$cache" "$dst"
    if [[ $key == fast ]]; then
        "$py" "$cross/prepare_motion.py" "$cache" "$dst"
        grep -E '^(W09_)?W44_squat ' "$dst/main/plan.txt" >"$dst/selected"
        test "$(wc -l <"$dst/selected")" -eq 2
    else
        "$py" "$route/sequence.py" "$cache" "$dst"
        grep '^W09_W44_joined ' "$dst/main/plan.txt" >"$dst/selected"
        test "$(wc -l <"$dst/selected")" -eq 1
    fi
    mv "$dst/selected" "$dst/main/plan.txt"
    TRP_W44_FRONT=soft "$cross/editor.sh" "$dst"
done
"$py" "$cross/audit.py" "$cache" "$out/fast"
"$py" "$route/check_route.py" "$cache" "$out/route"
