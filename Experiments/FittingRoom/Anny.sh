#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ${1:-} == --check ]]; then exec sha256sum --quiet -c SHA256SUMS; fi
exec ./TRP.sh "-TRPFittingRoom=$PWD/Room" "-TRPProfiles=$PWD/Profiles" \
    -sm5 -windowed -ResX=1440 -ResY=900 -nosound -NoSplash "$@"
