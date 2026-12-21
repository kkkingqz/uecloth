#!/usr/bin/env bash
# Run from the project root. Never overwrite captures.
set -euo pipefail
source "$(dirname "$0")/../MakeHuman/RigComparison/env.sh"
exp=$lab/PatternExpansion
root_out=$(realpath -m "$1")
mkdir "$root_out"
export patt=$PWD/Patterns/Womenswear
for k in primary repeat; do
    mkdir "$root_out/$k"
    (cd "$root_out/$k"; time PYTHONPATH="$OLDPWD/$libs" "$OLDPWD/$py" "$OLDPWD/$exp/resource.py") >"$root_out/$k/build.log" 2>&1
done
diff -rq "$root_out/primary/W13" "$root_out/repeat/W13"
cmp "$root_out/primary/seams.csv" "$root_out/repeat/seams.csv"
for b in B S T; do
    "$py" "$exp/placement.py" "$root_out" oriented "$b"
done
# Retain the two failed diagnostics for S without admitting them to the live test.
if ! "$py" "$exp/recover.py" "$root_out" S >"$root_out/recovery.log" 2>&1; then
    grep -q 'ValueError: repair failed' "$root_out/recovery.log" || exit 1
fi
"$py" "$exp/placement.py" "$root_out" relaxed S
"$py" "$exp/placement.py" "$root_out" raised S
for key in oriented/B raised/S oriented/T; do
    "$py" "$exp/package.py" "$root_out" "${key%/*}" "${key#*/}"
    "$exp/live.sh" "$root_out/$key"
    "$exp/audit.sh" "$root_out/$key"
done
"$py" "$exp/summarize.py" "$root_out"
"$exp/time_runs.sh" "$root_out"
