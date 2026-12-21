#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$(realpath -e "$1")
mode=$2
dst=$out/$mode
"$py" -I -B "$dressing/restore.py" "$cache" "$dst"
"$py" "$strap/prepare.py" "$cache" "$dst" "$mode"
TRP_W21_TEST=$mode "$cross/editor.sh" "$dst"
