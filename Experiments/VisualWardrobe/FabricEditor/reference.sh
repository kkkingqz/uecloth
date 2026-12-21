#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/env.sh"
room=Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/Room
dir=$(realpath -m "$1")
mode=${2:-play}
extra=()
if [[ $mode == check ]]; then extra=(-RenderOffscreen -unattended); fi
"$py" "$lab94/reference.py" "$room" "$dir" "$mode"
Experiments/BakedWardrobe/UEPlayback/editor.sh "$room" play "-TRPFabricLab=$dir" "${extra[@]}" >"$dir/run.log" 2>&1
if [[ $mode == check ]]; then grep V94_COMPLETE "$dir/run.log"; fi
