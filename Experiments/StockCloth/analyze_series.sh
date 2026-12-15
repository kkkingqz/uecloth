#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/../.."
# The two size queues can run during acquisition. Existing results are reused.
size=$3
for n in {1..540};do
    complete=0
    for run in Artifacts/StockCloth/*Z_Teagan_"$size"_*_720steps;do
        [[ -f "$run/SHA256SUMS" ]] || continue
        found=$(grep -Flx "$run" Artifacts/StockCloth/*Z_Geometry*/run.txt 2>/dev/null|head -1 || true)
        if [[ -n $found ]];then
            if [[ -f ${found%/*}/SHA256SUMS ]];then complete=$((complete+1));fi
            continue
        fi
        Experiments/StockCloth/measure.sh "$1" "$2" "$run"
        complete=$((complete+1))
    done
    if [[ $complete -ge 11 ]];then exit 0;fi
    sleep 5
done
exit 1
