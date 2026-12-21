#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ${1:-} == --check ]]; then exec sha256sum --quiet -c SHA256SUMS; fi
[[ -s Room/V12.txt ]] || { echo 'Missing Room/V12.txt. Extract the entire archive.' >&2; exit 1; }
exec ./TRP.sh "-TRPFittingRoom=\"$PWD/Room\"" -vulkan -windowed -ResX=1600 -ResY=960 \
    -nosound -nosplash '-ExecCmds=DisableAllScreenMessages,r.AntiAliasingMethod 1,r.MotionBlurQuality 0,r.ScreenPercentage 100,r.BloomQuality 0' "$@"
