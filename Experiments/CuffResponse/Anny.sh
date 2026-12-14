#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ${1:-} == --check ]]; then exec sha256sum -c SHA256SUMS;fi
exec ./TRP.sh "-TRPFit=$PWD/Anny.trp" "-TRPTune=$PWD" -TRPCuffStudy -TRPSubsteps=2 -TRPThickness=.20 \
    -sm5 -windowed -ResX=1440 -ResY=900 -nosound -NoSplash "$@"
