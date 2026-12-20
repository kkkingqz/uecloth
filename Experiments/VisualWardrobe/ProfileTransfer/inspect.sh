#!/usr/bin/env bash
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
cd "${1:?result root}"
export P0="$PWD"
py=${2:?python}
shift 2
pids=()
rc=0
for b in "$@"; do
    if ! "$py" "$src/check.py" pack "$b" >"$b/pack.log" 2>&1; then
        echo "$b pack error"
        rc=1
        continue
    fi
    read -r _ state _ < "$b/shell.status"
    if [[ $state != ok ]]; then
        echo "$b stopped during $state"
        continue
    fi
    (
        nice -n 14 "$py" "$src/../Reserve/motion.py" "$PWD" "$PWD/Editor" "$PWD" "$b" combined
        "$py" "$src/check.py" analyze "$b"
    ) >"$b/motion.log" 2>&1 &
    pids+=($!)
done
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
exit "$rc"
