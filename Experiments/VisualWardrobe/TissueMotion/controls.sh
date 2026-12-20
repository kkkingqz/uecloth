#!/usr/bin/env bash
set -euo pipefail
umask 077
ulimit -c 0
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
source Automation/result-directory.sh
base="$PWD/Artifacts/BakedWardrobe"
bt="$base/2026-12-18_21-20-25Z_SF7_Anny_B_T_Regional_Tissue"
ue="$base/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments"
export P0="$base/2026-12-17_09-43-46Z_P0_Anny_B_S_T_60Hz"
export AC="$base/2026-12-17_17-14-28Z_SF7_1_1_to_5_Adaptive_Core_Anny_B_S_T"
export PREV="$base/2026-12-17_17-39-58Z_SF7_Anny_S_Gravity_Motion_Support"
export SF7_PRESET="$PWD/Docs/Reports/BakedWardrobe/SF7_Preset_347/SF7_Anny_S_347.json"
export DENSE="$ue/S"
unset PYTHONPATH HFS DISPLAY WAYLAND_DISPLAY HOUDINI_OCL_VENDOR PYTHONOPTIMIZE
export TMPDIR="$HOME/.cache/sidefx/tmp" SHFS="$HOME/bin/sidefx/shfs"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
out=$(trp_result_directory "$PWD/Artifacts/VisualWardrobe" V02_1_Bare_B_S_T_Gravity_and_Inertia)
echo "$out"
git rev-parse HEAD > "$out/revision.txt"
exec >"$out/controls.log" 2>&1
mkdir "$out/icd"
printf '%s\n' libnvidia-opencl.so.1 >"$out/icd/nvidia.icd"
export OCL_ICD_VENDORS="$out/icd" HOUDINI_OCL_DEVICETYPE=GPU HOUDINI_OCL_DEVICENUMBER=0 HOUDINI_USE_HFS_OCL=0
sha256sum "$SF7_PRESET" "$here"/{controls.sh,control.py} "$ue/B/launcher-16/hython-trp" >"$out/inputs.sha256"
for b in B S T; do
    src="$bt/$b"
    rig="$src"
    if [[ $b == S ]]; then src="$ue/S/block2"; rig="$ue/S"; fi
    mkdir "$out/$b"
    ln -s "$src/targets.npz" "$rig/rig.npz" "$AC/$b/Reserve.npz" "$out/$b/"
    ln -s "$src/free" "$out/$b/reference"
    sha256sum "$src/targets.npz" "$rig/rig.npz" "$AC/$b/Reserve.npz" "$src/free"/{trajectory.npz,drive.npz,audit.json,force.vfl,inertia_factor.npy} >>"$out/inputs.sha256"
done
for mode in passive zero; do
    for b in B S T; do
        cd "$out/$b"
        export SF70="$PWD"
        echo "$b $mode $(date -u)"
        python3 -u - "$here" "$ue" "$b" "$mode" <<'PY'
from pathlib import Path
import sys
here, ue = map(Path, sys.argv[1:3])
sys.path.insert(0, str(here.parents[1] / 'BakedWardrobe/SideFX/VellumCloth'))
import run
run.root = ue/'B/launcher-16'
run.run_job(sys.argv[4], [here/'control.py', *sys.argv[3:]], timeout=0, allow_unattributed=True)
PY
    done
done
cd "$out"
sha256sum {B,S,T}/{passive,zero}/{trajectory.npz,drive.npz,force.vfl,inertia_factor.npy,audit.json,acceleration.npy,exit.json} >captures.sha256
sha256sum --quiet -c inputs.sha256 captures.sha256
