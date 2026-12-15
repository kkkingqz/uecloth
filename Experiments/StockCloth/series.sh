#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
p=Experiments/StockCloth
input=$1
size=$2
shift 2
fail=0
for mode in "$@";do
    "$p/run.sh" "$input" "$size" "$mode" || fail=1
done
exit "$fail"
