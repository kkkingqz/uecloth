#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
source Automation/ue-env.sh
export TRP_FABRICS=$(realpath -e "$1")
"$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" -run=pythonscript -EnablePlugins=PythonScriptPlugin,EditorScriptingUtilities \
    "-script=$PWD/Experiments/VisualWardrobe/FabricEditor/material.py" -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog \
    -stdout -FullStdOutLogOutput -NoLogTimes -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache"
