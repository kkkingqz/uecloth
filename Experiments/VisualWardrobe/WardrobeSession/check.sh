#!/usr/bin/env bash
# Use an empty test workspace. The real interactive profile must remain untouched.
set -euo pipefail
source "$(dirname "$0")/env.sh"
work=$(realpath -m "${1:?new test workspace}")
mkdir "$work"
if [[ -n ${2:-} ]]; then
    ln -s "$(realpath -e "$2")" "$work/catalog"
fi
for mode in matrix save reenter; do
    "$session_lab/run.sh" "$work" "$mode"
    cp "$work/last.txt" "$work/$mode.txt"
done
bad=$work/damaged
mkdir "$bad"
ln -s "$(realpath -e "$work/catalog")" "$bad/catalog"
printf 'truncated\n' >"$bad/last.txt"
sed 's/|315|/|99999|/' "$work/outfit.txt" >"$bad/outfit.txt"
"$session_lab/run.sh" "$bad" recover
"$py" "$session_lab/audit_session.py" "$work"
