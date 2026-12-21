#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
result=$(realpath "$(trp_result_directory "$root" V09_6_2_Anny_B_L_Cross_Motion)")
echo "$result"
git rev-parse HEAD >"$result/base"
out=$result/main_run
"$here/compile.sh" "$result" >"$result/compile.log" 2>&1
"$cross/series.sh" "$out" >"$result/main_run.log" 2>&1
"$py" -u "$cross/audit.py" "$cache" "$out" >"$result/audit.log" 2>&1
"$py" "$cross/shirt_check.py" "$cache" "$out" >"$result/alternative.log" 2>&1
"$py" "$cross/summary.py" "$cache" "$out" | tee "$result/summary.log"
