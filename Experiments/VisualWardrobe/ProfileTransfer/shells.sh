#!/usr/bin/env bash
# Separate each attempt, retain a failed body and continue the set.
set -euo pipefail
cd "${1:?run directory}"
export P0=$PWD HOUDINI_MAXTHREADS=12
a="${2:?AdaptiveCore directory}"
py="${3:?Python}"
shift 3
for b in "$@"; do
    start=$(date +%s%N)
    status=sdf
    if env -u PYTHONPATH "$HOME/bin/sidefx/hython-trp" "$a/generate.py" "$b" >"$b/generate.log" 2>&1; then
        split=$(date +%s%N)
        status=bind
        if PYTHONPATH="$a:$PYTHONPATH" "$py" -c 'import validate,sys; validate.bind(sys.argv[1],True)' "$b" >"$b/bind.log" 2>&1; then
            status=fit
            if "$py" "$a/fit.py" "$b" >"$b/fit.log" 2>&1; then status=ok; fi
        fi
    else
        split=$(date +%s%N)
    fi
    echo "$b $status $(( (split-start)/1000000 )) $(( ($(date +%s%N)-split)/1000000 ))" | tee "$b/shell.status"
done
