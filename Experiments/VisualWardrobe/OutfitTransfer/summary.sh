#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$(realpath -e "$1")
"$py" "$transfer/resources.py" "$out" "$cache" >"$out/resources.log" 2>&1
"$py" "$transfer/results.py" "$out" >"$out/results.log" 2>&1
"$strap/compile.sh" "$out" >"$out/compile.log" 2>&1
"$py" "$transfer/residual.py" "$out" >"$out/residual.log" 2>&1
for body in B S T; do
    "$py" "$transfer/inner.py" "$out/$body" >"$out/$body/inner.log" 2>&1
done
{ cat "$out/B/inner.csv"; tail -n+2 "$out/S/inner.csv"; tail -n+2 "$out/T/inner.csv"; } >"$out/inner.csv"
if [[ -d $out/S_unfiltered ]]; then
    "$py" "$transfer/clean.py" "$out" >"$out/clean.log" 2>&1
fi
{ cat "$out/B/front.csv"; tail -n+2 "$out/S/front.csv"; tail -n+2 "$out/T/front.csv"; } >"$out/front.csv"
