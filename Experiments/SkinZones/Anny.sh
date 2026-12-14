#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
exec ./TRP.sh "-TRPFit=$PWD/Anny.trp" "-TRPZones=$PWD/Anny.zones" -sm5 -windowed -ResX=1440 -ResY=900 -nosound -NoSplash "$@"
