#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
source Automation/ue-env.sh
fits=$(realpath "$1")
out="$PWD/Artifacts/SimonShirt/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Simon_34_glide_S2_motion"
echo "$out"
mkdir -p "$out"
cp Experiments/SimonShirt/{series.md,run.sh} Source/TRPCylinder/Private/{SleeveMotion.inl,HybridCloth.cpp,GarmentCompression.inl,GarmentTransfer.inl} "$out"
for d in "$fits"/{teagan,closed,relaxed,open}_{1,2,3};do
    echo "${d##*/}|$d/paths/34.bin|$d/paths/common.bin"
done >"$out/cases.txt"
flags=("-TRPShirts=$out" "-ShirtFits=$fits")
marker=SHIRTS
sha256sum "$fits"/*/paths/*.bin Binaries/Linux/libUnrealEditor-TRPCylinder.so >"$out/inputs.sha256"
args=("$PWD/TRP.uproject" -game "${flags[@]}" -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog -NoZenAutoLaunch "-ddc=(Local)" -NoLogTimes
  "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False"
  -stdout -FullStdOutLogOutput "-abslog=$out/editor.log" -corelimit=6 -useallavailablecores=false -NoLiveCoding)
printf '%q ' "${args[@]}" >"$out/arguments.txt"
timeout -k 8 300 "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "${args[@]}" >"$out/console.log" 2>&1
grep -F "TRP_${marker}_COMPLETE" "$out/console.log"
if grep -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$out/console.log";then exit 1;fi
for i in {1..10};do grep -q "Daemon is exiting" "$out/console.log" && break;sleep 1;done
(cd "$out";find . -type f ! -name SHA256SUMS -print0|sort -z|xargs -0 sha256sum >SHA256SUMS;sha256sum --quiet -c SHA256SUMS)
