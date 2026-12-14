#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
scene="-TRPReplay=$PWD/Anny.motion"
if [[ ${1:-} == --two ]]; then
    shift
elif [[ ${1:-} == --cuff ]]; then
    scene="-TRPReplay=$PWD/CorrectedElbow.motion"
    shift
elif [[ ${1:-} == --fit ]]; then
    scene="-TRPZones=$PWD/Anny.zones"
    shift
elif [[ -f FourSteps.motion ]]; then
    scene="-TRPReplay=$PWD/FourSteps.motion"
fi
exec ./TRP.sh "-TRPFit=$PWD/Anny.trp" "$scene" -sm5 -windowed -ResX=1440 -ResY=900 -nosound -NoSplash "$@"
