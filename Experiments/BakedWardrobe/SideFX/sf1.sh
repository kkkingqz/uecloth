#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
umask 077
source Automation/result-directory.sh
out=$(trp_result_directory "$PWD/Artifacts/BakedWardrobe" SF1_SideFX_Engine_Indie_Headless)
echo "$out"
d=Experiments/BakedWardrobe/SideFX
root="$HOME/bin/sidefx"
export TMPDIR="$HOME/.cache/sidefx/tmp"
mkdir -p "$TMPDIR"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR" PYTHONDONTWRITEBYTECODE=1
unset DISPLAY WAYLAND_DISPLAY
ulimit -c 0
cmp "$d/hython-trp" "$root/hython-trp"
"$root/launcher/bin/houdini_installer" list "$root/hfs22.0.508" >"$out/status.txt" 2>&1
grep -Eq '22\.0\.508[[:space:]]+YES[[:space:]]*$' "$out/status.txt"
python3 "$d/check_launch.py" "$out/probe" >"$out/probe.log" 2>&1
cat "$out/probe/cycles.csv"
