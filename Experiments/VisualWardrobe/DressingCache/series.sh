#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/env.sh"
result=$(realpath -e "${1:?new result folder}")
work=$result/checked
mkdir "$work"
"$py" -u "$dressing/build_cache.py" "$work" >"$work/build.log" 2>&1
"$py" -u "$dressing/build_cache.py" "$work" >"$work/reuse.log" 2>&1
"$here/compile.sh" "$work" >"$work/compile.log" 2>&1
"$dressing/check_ue.sh" "$work" >"$work/check_ue.log" 2>&1
"$py" -u "$dressing/verify.py" "$work" >"$work/verify.log" 2>&1
"$py" "$dressing/tests.py" "$work/package" >"$work/tests.log" 2>&1
