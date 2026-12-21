#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$1
"$py" -I -B "$dressing/restore.py" "$cache" "$out"
"$py" "$route/sequence.py" "$cache" "$out"
"$cross/editor.sh" "$out"
