#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
scene=(-TRPFullSleeve -TRPThickness=0.20 -TRPSubsteps=4)
if [[ ${1:-} == --cuff ]]; then
    scene=("-TRPRig=$PWD/Cuff")
    shift
elif [[ -f fold.bin ]]; then
    scene+=(-TRPAdaptive)
fi
exec ./TRP.sh "-TRPFit=$PWD/Anny.trp" "-TRPTune=$PWD" "${scene[@]}" -sm5 -windowed -ResX=1440 -ResY=900 -nosound -NoSplash "$@"
