#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
UE_ROOT=${UE_ROOT:-$HOME/UE5/UnrealEngine-5.9.0}
mkdir -p Artifacts/G0-02
"$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh" TRPEditor Linux Development \
    -Project="$PWD/TRP.uproject" -MaxParallelActions="${TRP_JOBS:-4}" -NoUBA -UsePrecompiled -gather "$@" \
    2>&1 | tee "Artifacts/G0-02/build-$(date -u +%Y%m%dT%H%M%S%NZ).log"
