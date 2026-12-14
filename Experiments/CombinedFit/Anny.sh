#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
root="$PWD/Shirts"
body=A
if [[ ${1:-} =~ ^[A-E]$ ]]; then body=$1; shift; fi
if [[ ${1:-} == --check ]]; then
    cd "$root"
    exec sha256sum -c SHA256SUMS
fi
exec ./TRP.sh "-TRPFit=$root/$body/Anny.trp" "-TRPTune=$root/$body" "-TRPPatterns=$root" \
    -TRPCombined -TRPShirt -TRPShirtBend=.95 -TRPShirtEdge=.78 -TRPThickness=.20 -TRPSubsteps=4 \
    -TRPShirtReference=44 -TRPShirtCarry=.12 -TRPShirtFriction=.5 -TRPShirtDamping=.025 \
    -sm5 -windowed -ResX=1440 -ResY=900 -nosound -NoSplash "$@"
