#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/ue-env.sh
source Automation/result-directory.sh
out=$(trp_result_directory "$PWD/Artifacts/NativeCuff" "ChaosCloth_ChaosFlesh_Cylinder_AnnyBase_30_27cm")
echo "$out"
if (( $# )); then input=$1; else
    TRP_ARM_ROWS=49 ./Automation/anny.sh > "$out/export.log"
    input=$(head -n1 "$out/export.log")
fi
(cd "$input" && sha256sum --quiet -c SHA256SUMS)
cp "$input"/{arm-base.obj,cuff-base.obj} "$out/"
{
    git rev-parse HEAD
    git status --short
    cat "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor.version"
    sha256sum Binaries/Linux/libUnrealEditor-TRPCylinder.so Source/TRPCylinder/Private/Native* Source/TRP/Private/NativeCloth.cpp Source/TRP/Public/NativeCuff.h
} > "$out/environment.txt"
timeout --kill-after=15s "${TRP_TIMEOUT:-300s}" "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" \
    "$PWD/TRP.uproject" -game "-TRPNative=$out" -nullrhi -nosound -unattended \
    -nosplash -nop4 -NoCrashDialog -stdout -FullStdOutLogOutput -NoLogTimes \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" \
    -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache" > "$out/run.log" 2>&1
grep -F 'TRP_NATIVE_COMPLETE' "$out/run.log"
grep -Fq 'LogExit: Exiting.' "$out/run.log"
if grep -m 4 -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:|too large dx size)' "$out/run.log"; then
    exit 1
fi
.venv-anny/bin/python Automation/native-cuff-report.py "$out"
(cd "$out" && sha256sum arm-base.obj cuff-base.obj cloth.csv cloth-basic.csv anny-cloth-basic.csv flesh.csv spheres.csv anny-cloth.csv anny-flesh.csv measurements.csv profiles.svg >SHA256SUMS)
