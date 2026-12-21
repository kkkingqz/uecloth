#!/usr/bin/env bash
# One UE process per cohort, so S and B can run while T is being fitted.
set -euo pipefail
source "$(dirname "$0")/env.sh"
out=$(realpath "$1")
for group in SB T; do
    if [[ ${2:-} == follow ]]; then
        last=${group: -1}
        until [[ -s $out/prepared/W21_$last/combined.csv ]]; do
            if grep -q Traceback "$out/prepare.log"; then exit 1; fi
            sleep 4
        done
    fi
    root=$out/$group
    mkdir "$root"
    ln -s "$out/prepared" "$root/prepared"
    "$py" "$here/catalog.py" "$root" "$ax" "$h" "$c5" >"$root/catalog.log" 2>&1
    "$here/editor.sh" "$root" "$ax" "$h" "$c5" >"$root/editor.log" 2>&1
    cat "$root/editor.log"
done
