#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -e "$1")
editor=$here/../TissueLab/editor.sh
"$editor" "$out/jump" check "$out/jump-run" -TRPMotionStream >"$out/jump.log" 2>&1
grep TRP_TISSUE_CHECK_COMPLETE "$out/jump.log"
mkdir "$out/bad"
cp "$out/jump"/{profiles.txt,clips.txt,*.bin} "$out/bad/"
printf 'continue start\n' > "$out/bad/route.txt"
rc=0
"$editor" "$out/bad" check "$out/bad-run" -TRPMotionStream >"$out/bad.log" 2>&1 || rc=$?
echo "bad route status $rc"
[[ $rc == 1 ]] && ! grep -q TRP_TISSUE_CHECK_COMPLETE "$out/bad.log" || exit 1
