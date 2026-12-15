#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
p=Experiments/HybridCloth
cache=$1
source=$2
body=$3
shift 3
for mode in "$@"; do
    for track in common paths; do
        for size in 32 34; do
            if [[ $mode == fixed && $track == common ]]; then
                "$p/run.sh" "$cache" "$size" paths "$mode" 100
            fi
            result=$("$p/run.sh" "$cache" "$size" "$track" "$mode")
            echo "$result"
            dir=${result%%$'\n'*}
            if [[ $track == common ]]; then
                "$p/measure.sh" "$source" "$body" "$dir" &
            else
                "$p/measure.sh" "$cache" "$cache" "$dir" &
            fi
            pids+=($!)
            if (( ${#pids[@]} >= 2 )); then
                wait "${pids[0]}"
                pids=("${pids[@]:1}")
            fi
        done
    done
done
for pid in "${pids[@]}";do wait "$pid";done
