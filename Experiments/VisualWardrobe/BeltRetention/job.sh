#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
base=$PWD/Experiments/BakedWardrobe
if [[ $3 == S ]]; then
    source "$base/SideFX/PatternShowcase/environment.sh"
else
    source "$base/UEPlayback/Matrix/env.sh" "$3"
fi
echo "$(date -u) $*"
PYTHONPATH="$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs" "$py" "$here/launch.py" "$@"
