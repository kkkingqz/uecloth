#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$1
shift
"$py" -I -B "$dressing/restore.py" "$cache" "$out"
"$py" "$cross/prepare_motion.py" "$cache" "$out" "$@"
"$cross/editor.sh" "$out"
