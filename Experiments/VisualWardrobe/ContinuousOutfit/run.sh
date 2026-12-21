#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
result=$(realpath "$(trp_result_directory "$root" V09_6_3_Anny_B_L_Continuous_Outfit)")
echo "$result"
git rev-parse HEAD >"$result/base"
out=$result/data
"$here/compile.sh" "$result" >"$result/compile.log" 2>&1
"$route/launch.sh" "$out" >"$result/launch.log" 2>&1
"$py" "$route/controls.py" "$cache" "$out" >"$result/controls.log" 2>&1
"$py" "$route/check_route.py" "$cache" "$out" >"$result/check.log" 2>&1
"$py" "$route/metrics.py" "$cache" "$out" | tee "$result/metrics.log"
"$py" "$route/contact_report.py" "$out" | tee "$result/contact.log"
