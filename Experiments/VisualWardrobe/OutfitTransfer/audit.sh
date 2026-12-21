#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$(realpath -e "$1")
profile=$2
shift 2
d=$out/$profile
"$here/compile.sh" "$d" >"$d/compile.log" 2>&1
"$py" "$transfer/check.py" "$d" "$profile" "$@" >"$d/check.log" 2>&1
TRP_W44_FRONT=soft "$py" -u "$transfer/control.py" "$d" >"$d/control.log" 2>&1
