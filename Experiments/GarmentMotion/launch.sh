#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
source Automation/ue-env.sh
p=Experiments/GarmentMotion
mode=$1; cache=$(realpath "$2")
out="$PWD/Artifacts/GarmentMotion/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Anny_A_sleeve_${mode}"
echo "$out"
mkdir -p "$out"
cp "$p"/{series.md,launch.sh} Source/TRPCylinder/Private/{SleeveLength.h,ClothSignal.inl} "$out"
readarray -t roots <"$cache/sources.txt"
if [[ "$mode" == signal ]];then
    mkdir "$out/stock"
    stock=$(realpath "$3")
    (cd "$stock";sha256sum --quiet -c SHA256SUMS)
    .venv-anny/bin/python - "$stock" "${roots[0]}" "$out/stock" <<'PY'
import sys,numpy as np
from pathlib import Path
s,d,out=map(Path,sys.argv[1:])
p=np.load(d/'skeleton.npz')['poses']
b=(s/'skeleton.bin').read_bytes()
(out/'skeleton.bin').write_bytes(b[:-p.nbytes]+p.transpose(0,1,3,2).astype('f').tobytes())
(out/'34.bin').write_bytes((s/'34.bin').read_bytes())
PY
    flags=("-TRPClothSignal=$out" "-StockInput=$out/stock" "-LengthTable=$cache/34_budget.bin")
    marker=CLOTH_SIGNAL
else
    cp Source/TRPCylinder/Private/{SleeveMotion.inl,HybridCloth.cpp,GarmentCompression.inl} "$out"
    flags=("-TRPSleeveMotion=$out" "-LengthCache=$cache" "-LooseRoot=${roots[0]}" "-TightRoot=${roots[1]}" "-MotionMode=$mode")
    marker=SLEEVE_MOTION
fi
sha256sum "$cache"/*bin Binaries/Linux/libUnrealEditor-TRPCylinder.so >"$out/inputs.sha256"
args=("$PWD/TRP.uproject" -game "${flags[@]}" -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog -NoZenAutoLaunch "-ddc=(Local)" -NoLogTimes
  "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False"
  -stdout -FullStdOutLogOutput "-abslog=$out/editor.log" -corelimit=6 -useallavailablecores=false -NoLiveCoding)
printf '%q ' "${args[@]}" >"$out/arguments.txt"
timeout -k 8 300 "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "${args[@]}" >"$out/console.log" 2>&1
grep -F "TRP_${marker}_COMPLETE" "$out/console.log"
if grep -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$out/console.log";then exit 1;fi
for i in {1..10};do grep -q "Daemon is exiting" "$out/console.log" && break;sleep 1;done
(cd "$out";find . -type f ! -name SHA256SUMS -print0|sort -z|xargs -0 sha256sum >SHA256SUMS;sha256sum --quiet -c SHA256SUMS)
