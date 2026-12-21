#!/usr/bin/env bash
# Read the archived audit scalars, never overwrite the measured trajectories.
source "$(dirname "$0")/env.sh"
previous=$(realpath -e "$1")
test -s "$previous/reference/W09_W21_full0/timing.csv"
test -s "$previous/compare/W09_W44_fast0/timing.csv"
out=$(realpath "$(trp_result_directory "$root" V09_6_6_Anny_B_L_Timing_Repeat)")
echo "$out"
git rev-parse HEAD >"$out/base"
printf '%s\n' "$previous" >"$out/control.txt"
g++ -shared -O3 -fPIC "$cost/volume.cpp" -o "$out/volume.so"
"$cost/launch.sh" "$out" timing >"$out/timing.log" 2>&1
"$py" "$cost/costs.py" "$out" timing
{
    cut -c67- "$previous/inputs.sha256"
    printf '%s\n' "$previous"/{reference,compare}/W09_*/timing.csv "$cost"/*.{cpp,py,sh}
} | LC_ALL=C sort -u | xargs sha256sum >"$out/inputs.sha256"
(cd "$out" && find . -type f ! -name outputs.sha256 ! -name inputs.sha256 -print0 |
    LC_ALL=C sort -z | xargs -0 sha256sum >outputs.sha256)
