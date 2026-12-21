#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
here=Experiments/VisualWardrobe/WaistSupport
out=$(realpath "$1")
prior=$(realpath "$2")
while read -r name src mode; do
    if [[ -e "$out/$name" ]]; then
        grep -q '"exit": 0' "$out/$name/motion/W49/exit.json"
        continue
    fi
    "$here/job.sh" "$out" "$prior" "$name" "$src" "$mode" >"$out/$name.log" 2>&1
done <"$here/jobs.txt"
