#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
source Automation/ue-env.sh
source Automation/result-directory.sh
src=${1:?pass the complete bending output directory}
out=$(trp_result_directory "$PWD/Artifacts/FabricMechanics" Fabric01_5_Cylinder40mm_ThreeStarts)
echo "$out"
d=Experiments/FabricMechanics
cp "$d/Bending.md" "$out/protocol.md"
cp "$src/head" "$out/head"
python3 "$d/engine_manifest.py" "$out" "$UE_ROOT"
cmp "$src/engine.json" "$out/engine.json"
# The .sample payloads are copied verbatim apart from the repeat count.
# Check the input and solver code, and record the current analysis scripts.
(cd "$src" && sha256sum --quiet -c data.sha256)
grep -E ' (Source/|Experiments/FabricMechanics/(samples|bending_inputs)[.]py$)' "$src/sources.sha256" | sha256sum --quiet -c -
sha256sum "$d"/*.py "$d/repeat_cylinder.sh" > "$out/sources.sha256"
grep ' Source/' "$src/sources.sha256" >> "$out/sources.sha256"
.venv-anny/bin/python - "$src" "$out" <<'PY'
import json,sys,struct,shutil
from pathlib import Path
src,out = map(Path,sys.argv[1:])
for file in src.glob('cylinder_*.sample'):
    cfg = json.loads(file.with_suffix('.json').read_text())
    assert cfg['clock']['repeats']==1
    cfg['clock']['repeats']=3
    (out/file.with_suffix('.json').name).write_text(json.dumps(cfg,indent=2))
    buf = bytearray(file.read_bytes())
    assert struct.unpack_from('<i',buf,32)==(1,)
    struct.pack_into('<i',buf,32,3)
    (out/file.name).write_bytes(buf)
    shutil.copyfile(str(file)+'.fixture',str(out/file.name)+'.fixture')
assert len(list(out.glob('*.sample')))==11
PY
timeout -k 15s 600s "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" \
    -game "-TRPFabricMechanics=$out" -TRPFabricAudit -TRPFabricBending -TRPFabricConvergence -ForceDPCVars=p.ChaosCloth.Solver.DisableTimeDependentNumIterations=1 -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" \
    -stdout -FullStdOutLogOutput -NoLogTimes -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache" \
    >"$out/editor.log" 2>&1
grep -Fq 'TRP_FABRIC_COMPLETE' "$out/editor.log"
grep -Fq 'LogExit: Exiting.' "$out/editor.log"
if grep -m 1 -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$out/editor.log"; then exit 1; fi
(cd "$out" && sha256sum ./*.sample ./*.raw ./*.json ./*.stages ./*.fixture ./*.sample.*.csv >data.sha256)
PYTHONPATH="$d" .venv-anny/bin/python - "$src" "$out" <<'PY'
import csv,sys
from pathlib import Path
from bending import measure
src,out = map(Path,sys.argv[1:])
rows = []
for file in sorted(out.glob('*.sample')):
    control = (src/(file.name+'.0.stages')).read_bytes()
    for rep in range(3):
        _,row = measure(file,rep)
        trace = (out/(file.name+f'.{rep}.stages')).read_bytes()
        assert len(trace)==len(control)
        frame_bytes = len(trace)//360
        row['first_difference_frame'] = next((i//frame_bytes+1 for i in range(0,len(trace),frame_bytes)
            if trace[i:i+frame_bytes]!=control[i:i+frame_bytes]),0)
        rows.append(row)
with (out/'cylinder.csv').open('w') as stream:
    writer = csv.DictWriter(stream,rows[0],lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
PY
(cd "$out" && sha256sum cylinder.csv ./*.curve.csv >analysis.sha256)
