#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/../.."
source Automation/ue-env.sh
source Automation/result-directory.sh
e=Experiments/TissueUnderCloth
d=$(trp_result_directory "$PWD/Artifacts/GarmentMotion" Teagan_42_recordings_pressure_replay)
echo "$d"
src=$(realpath "$1")
grep -q 'TRP_RELEASE_COMPLETE' "$src/console.log"
cp "$e"/{series.md,replay.sh} Source/TRPCylinder/Private/{GarmentMotion.inl,TissueMovement.h} "$d"
cut -d'|' -f3 "$src/cases.txt" >"$d/names.txt"
ln -s "$src"/*.{bin,input,skin} "$d/"
.venv-anny/bin/python - "$src" "$d" <<'PY'
from pathlib import Path
import numpy as np,sys
s,d=map(Path,sys.argv[1:])
ref=Path((s/'reference.txt').read_text().strip())
for p in d.glob('*.input'):
    np.load(ref/(p.stem[-1]+'.npz'))['marks'].astype('i').tofile(p.with_suffix('.marks'))
PY
sha256sum Binaries/Linux/libUnrealEditor-TRPCylinder.so "$d"/*.{marks,input,skin} "$d/names.txt" >"$d/inputs.sha256"
args=("$PWD/TRP.uproject" -game "-TRPMotionReplay=$d"
 -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog -NoZenAutoLaunch "-ddc=(Local)" -NoLogTimes
 "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False"
 -stdout -FullStdOutLogOutput "-abslog=$d/editor.log" -corelimit=24 -useallavailablecores=false -NoLiveCoding)
printf '%q ' "${args[@]}" >"$d/arguments.txt"
time timeout -k 8 1200 "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "${args[@]}" >"$d/console.log" 2>&1
grep -F 'TRP_MOTION_REPLAY_COMPLETE' "$d/console.log"
if grep -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$d/console.log";then exit 1;fi
