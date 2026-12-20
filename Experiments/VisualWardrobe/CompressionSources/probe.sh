#!/usr/bin/env bash
# Additional S control, in a new directory; does not edit the original run.
set -euo pipefail
umask 077
ulimit -c 0
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
source Automation/result-directory.sh
src=$(realpath -e "${1:?directory produced by run.sh}")
(cd "$src"; sha256sum --quiet -c captures.sha256)
source Experiments/BakedWardrobe/SideFX/PatternShowcase/environment.sh
launcher="$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/B/launcher-16/hython-trp"
out=$(trp_result_directory "$PWD/Artifacts/VisualWardrobe" V03_2_Anny_S_Vellum_Center_Repeat)
echo "$out"
ln -s "$src/input" "$src/vellum" "$out/"
for mode in repeat center; do
    mkdir -p "$out/$mode/S/chest.L"
    ln -s "$src/vellum/S/"*.npz "$out/$mode/S/"
    args=()
    if [[ $mode == center ]]; then args+=(center); fi
    (cd "$out/$mode/S/chest.L"
     export SF70="$out/$mode/S"
     time "$launcher" "$here/vellum.py" chest.L "${args[@]}") >"$out/$mode.log" 2>&1
done
"$py" "$here/probe.py" "$out" "$src/inspect.so"
