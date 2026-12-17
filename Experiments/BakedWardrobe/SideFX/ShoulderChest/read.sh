#!/usr/bin/env bash
set -euo pipefail
w=$(realpath "$(dirname "$0")/../TeeLift")
py=$1
p0=$2
p1=$3
src="$PWD/input"
cases=(S_bare S_grip)
if [[ -d S_slick ]]; then cases+=(S_slick); fi
printf '%s\0' "${cases[@]}" | xargs -0 -P 3 -n 1 "$py" "$w/measure_lift.py" "$p0" "$p1" "$src" >analysis.log 2>&1
"$py" "$w/summary.py" "${cases[@]}"
"$py" "$w/contact.py" "$src" "${cases[@]}"
"$py" "$w/regions.py" "$p0" "$src" "${cases[@]}"
"$py" "$w/inspect_skin.py" "$src" "${cases[@]}" >rotations.log
