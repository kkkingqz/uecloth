#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
source Automation/ue-env.sh
input=$(realpath "$1")
size=$2
track=$3
mode=$4
steps=${5:-720}
case $mode in
    skin) id=0;; raw|pose) id=1;; slide|glide) id=2;; fixed) id=3;; smooth) id=4;; *) exit 2;;
esac
out="$PWD/Artifacts/HybridCloth/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_${track}_${size}_${mode}_${steps}steps"
echo "$out"
mkdir -p "$out"
cp Experiments/HybridCloth/{series.md,run.sh} Source/TRPCylinder/Private/HybridCloth.cpp "$out/"
(cd "$input"; sha256sum --quiet -c SHA256SUMS)
sha256sum "$input/SHA256SUMS" Binaries/Linux/libUnrealEditor-TRPCylinder.so >"$out/inputs.sha256"
limit=180
args=("$PWD/TRP.uproject" -game "-TRPHybrid=$out" "-HybridInput=$input/$size.bin" "-HybridTrack=$input/$track.bin" "-ModeTRP=$id" "-StepsTRP=$steps"
  -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog -NoZenAutoLaunch "-ddc=(Local)" -NoLogTimes
  "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False"
  -stdout -FullStdOutLogOutput "-abslog=$out/editor.log" -corelimit=6 -useallavailablecores=false -NoLiveCoding)
printf '%q ' "${args[@]}" >"$out/arguments.txt"
timeout -k 8 "$limit" "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "${args[@]}" >"$out/console.log" 2>&1
grep -F 'TRP_HYBRID_COMPLETE' "$out/console.log"
if grep -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$out/console.log";then exit 1;fi
(cd "$out"; sha256sum * | grep -v "  console.log$" >SHA256SUMS)
