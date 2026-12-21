#!/usr/bin/env bash
source "$(dirname "$0")/../OutfitTransfer/env.sh"
d=$(realpath -e "$1")
grep -q 'V07_COMPLETE 2' "$d/live/main/run.log"
grep -q 'hardware=1 timestamps=1 solver=CPU' "$d/live/main/run.log"
"$here/compile.sh" "$d"
"$py" "$cross/audit.py" "$d/fit/package" "$d/live"
