#!/usr/bin/env bash
source "$(dirname "$0")/../OutfitTransfer/env.sh"
out=$(realpath -e "$1")
shift
(( $# > 0 ))
export TRP_ANNY_BODY=$out/body
for body in "$@"; do
    dir=$out/$body
    (time "$transfer/live.sh" "$out" "$body") >"$dir/live.log" 2>&1
    (time "$transfer/audit.sh" "$out" "$body") >"$dir/audit.log" 2>&1
    "$py" "$transfer/front.py" "$out" "$body" >"$dir/front.log" 2>&1
done
"$py" "$transfer/resources.py" "$out" "$cache" "$@" >"$out/resources.log" 2>&1
"$py" "$transfer/results.py" "$out" "$@"
"$strap/compile.sh" "$out" >"$out/compile.log" 2>&1
"$py" "$transfer/residual.py" "$out" "$@"
"$transfer/timing.sh" "$out" "$@" >"$out/timing.log" 2>&1
"$py" "$transfer/cost.py" "$out" "$@"
"$py" "$lab/BodyExpansion/summary.py" "$out" "$@"
"$lab/BodyExpansion/manifest.sh" "$out" "$@"
