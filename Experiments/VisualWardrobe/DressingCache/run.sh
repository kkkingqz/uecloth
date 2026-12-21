#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/env.sh"
result=$(realpath "$(trp_result_directory "$root" V09_6_1_Anny_B_L_Reusable_Dressing)")
echo "$result"
git rev-parse HEAD >"$result/base"
"$dressing/series.sh" "$result"
