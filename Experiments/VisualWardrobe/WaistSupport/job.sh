#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/../../.."
here=$PWD/Experiments/VisualWardrobe/WaistSupport
source Experiments/BakedWardrobe/UEPlayback/Matrix/env.sh B
export PYTHONPATH="$PWD/Experiments/VisualWardrobe/BeltRetention:$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs"
"$py" "$here/launch.py" "$@"
