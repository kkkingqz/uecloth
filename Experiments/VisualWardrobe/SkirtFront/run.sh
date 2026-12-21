#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$(realpath "$(trp_result_directory "$root" V09_6_4_Anny_B_L_Skirt_Front)")
echo "$out"
git rev-parse HEAD >"$out/base"
"$here/compile.sh" "$out" >"$out/compile.log" 2>&1
"$py" "$front/replay.py" "$out" "$cache" "$session" "$ax" >"$out/isolate.log" 2>&1
"$py" "$front/moving.py" "$out" "$cache" "$single" "$continuous" >"$out/paired.log" 2>&1
"$py" "$front/moving.py" "$out" "$cache" "$single" "$continuous" --probe >"$out/probe.log" 2>&1
"$front/live.sh" "$out" >"$out/live.log" 2>&1
"$py" "$front/panel.py" "$cache" "$out" >"$out/panel.log" 2>&1
"$py" "$front/diagnose.py" "$cache" "$out"
