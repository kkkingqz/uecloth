#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
source Automation/ue-env.sh
p=Experiments/GarmentCompression
label=$1 size=$2 track=$3 src=$(realpath "$4") body=$(realpath "$5")
out="$PWD/Artifacts/GarmentCompression/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_${label}_Teagan_${size}_${track}_compression"
mkdir -p "$out"
echo "$out"
cp "$p"/{series.md,run.sh,inputs.py} Source/TRPCylinder/Private/{GarmentCompression.inl,HybridCloth.cpp} "$out"
printf "%s\n" "$label" "$size" "$track" "$src" "$body" >"$out/source.txt"
(cd "$body";sha256sum --quiet -c SHA256SUMS)
sha256sum Binaries/Linux/libUnrealEditor-TRPCylinder.so "$src"/{"$size.bin","$size.npz","$track.bin"} "$body"/{body.npy,skeleton.npz,scenario.csv} >"$out/inputs.sha256"
.venv-anny/bin/python "$p/inputs.py" "$src" "$body" "$out" "$size" >"$out/prep.log"
args=("$PWD/TRP.uproject" -game "-TRPCompression=$out" "-HybridInput=$src/$size.bin" "-HybridTrack=$src/$track.bin"
  -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog -NoZenAutoLaunch "-ddc=(Local)" -NoLogTimes
  "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False"
  -stdout -FullStdOutLogOutput "-abslog=$out/editor.log" -corelimit=6 -useallavailablecores=false -NoLiveCoding)
printf '%q ' "${args[@]}" >"$out/arguments.txt"
timeout -k 8 300 "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "${args[@]}" >"$out/console.log" 2>&1
grep -F 'TRP_COMPRESSION_COMPLETE' "$out/console.log"
if grep -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$out/console.log";then exit 1;fi
# The sponsored trace server may append its shutdown lines after the editor exits.
for i in {1..10};do grep -q "Daemon is exiting" "$out/console.log" && break; sleep 1;done
(cd "$out";sha256sum */*.bin */*.csv *.* >SHA256SUMS && sha256sum --quiet -c SHA256SUMS)
