#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
rootdir=$(realpath -e "$1")
for mode in standard narrow; do
    out=$rootdir/$mode
    until test -s "$out/main/plan.txt"; do sleep 1; done
    while read -r name _; do
        if [[ -s "$out/$name/measure.csv" ]]; then continue; fi
        until test -s "$out/main/$name.solver" && grep -q "^end $name " "$out/worker.log"; do sleep 1; done
        "$py" "$strap/check.py" "$cache" "$out" "$name"
    done <"$out/main/plan.txt"
done
