#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
source Automation/ue-env.sh
p=Experiments/StockCloth
input=$(realpath "$1")
size=$2
mode=$3
steps=${4:-720}
repeats=${5:-3}
kind=Teagan
options=()
if [[ ${CHECK_ASSET:-0} == 1 ]];then
    kind=AssetCheck
    options=(-CheckStockAsset)
fi
out="$PWD/Artifacts/StockCloth/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_${kind}_${size}_${mode}_${steps}steps"
echo "$out"
mkdir -p "$out"
cp "$p/asset-check.txt" "$p/series.md" "$p/run.sh" Source/TRPCylinder/Private/StockCloth.cpp "$out/"
(cd "$input"; sha256sum --quiet -c SHA256SUMS)
sha256sum "$input/SHA256SUMS" Binaries/Linux/libUnrealEditor-TRPCylinder.so >"$out/inputs.sha256"
limit=1300
if (( steps<100 )); then limit=120;fi
args=("$PWD/TRP.uproject" -game "${options[@]}" "-TRPStock=$out" "-StockInput=$input" "-SizeTRP=$size" "-ModeTRP=$mode" "-StepsTRP=$steps" "-RepeatsTRP=$repeats"
  -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog -NoZenAutoLaunch "-ddc=(Local)" -NoLogTimes
  "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False"
  -stdout -FullStdOutLogOutput "-abslog=$out/editor.log" -corelimit=6 -useallavailablecores=false -NoLiveCoding)
printf '%q ' "${args[@]}" >"$out/arguments.txt"
timeout -k 8 "$limit" "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "${args[@]}" >"$out/console.log" 2>&1
grep -F 'TRP_STOCK_COMPLETE' "$out/console.log"
if grep -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$out/console.log";then exit 1;fi
(cd "$out"; sha256sum * >SHA256SUMS)
