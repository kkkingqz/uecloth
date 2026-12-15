#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
source Automation/ue-env.sh
base=$(realpath "$1")
out="$PWD/Artifacts/GarmentTransfer/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Teagan_dress_and_resume"
echo "$out"
mkdir "$out"
cp Experiments/GarmentTransfer/{series.md,replay.sh} Source/TRPCylinder/Private/{HybridCloth.cpp,GarmentTransfer.inl} "$out"
for label in A D F;do
    for size in 32 34;do
        echo "${label}_$size|$base/$label/catalog/$size/runtime.bin|$base/$label/paths/common.bin"
    done
done >"$out/cases.txt"
if [[ $# == 2 ]];then
    .venv-anny/bin/python - "$base" "$2" >>"$out/cases.txt" <<'PY'
import sys,csv
from pathlib import Path
base,study=map(lambda a:Path(a).resolve(),sys.argv[1:])
for folder in sorted(study.glob('[123]_*')):
    for r in csv.DictReader((folder/'items.csv').open()):
        if int(r['hit']):continue
        runtime=folder/'catalog'/r['key']/'runtime.bin'
        print(f"{folder.name}_{r['phase']}_{r['item']}|{runtime}|{base}/D/paths/common.bin")
PY
fi
sha256sum Binaries/Linux/libUnrealEditor-TRPCylinder.so >"$out/module.sha256"
args=("$PWD/TRP.uproject" -game "-TRPTransfer=$out"
  -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog -NoZenAutoLaunch "-ddc=(Local)" -NoLogTimes
  "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False"
  -stdout -FullStdOutLogOutput "-abslog=$out/editor.log" -corelimit=6 -useallavailablecores=false -NoLiveCoding)
printf '%q ' "${args[@]}" >"$out/arguments.txt"
timeout -k 8 180 "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "${args[@]}" >"$out/console.log" 2>&1
grep -F 'TRP_TRANSFER_COMPLETE' "$out/console.log"
if grep -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$out/console.log";then exit 1;fi
(cd "$out"; sha256sum * | grep -v "  console.log$" >SHA256SUMS)
