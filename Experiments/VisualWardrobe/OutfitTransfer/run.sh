#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$(realpath "$(trp_result_directory "$root" V09_6_7_Anny_B_S_T_L_Outfit_Transfer_and_Return)")
echo "$out"
git rev-parse HEAD >"$out/base"
"$transfer/setup.sh" "$out" B S T
for body in B S T; do
    "$transfer/live.sh" "$out" "$body" >"$out/$body/live.log" 2>&1
    "$transfer/audit.sh" "$out" "$body"
    "$py" "$transfer/front.py" "$out" "$body" >"$out/$body/front.log" 2>&1
done
"$transfer/summary.sh" "$out"
python3 "$cost/watch.py" quiet >"$out/timing.before.log"
"$transfer/timing.sh" "$out" B S T >"$out/timing.log" 2>&1
"$py" "$transfer/cost.py" "$out" >"$out/cost.log" 2>&1
"$transfer/manifest.sh" "$out"
