#!/usr/bin/env bash
# Reproduce the V09.1 synchronous UE editor study.
set -euo pipefail
umask 077
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
lab=Experiments/VisualWardrobe
here=$lab/FramePipeline
h=Artifacts/VisualWardrobe/2026-12-20_19-32-18Z_V08_4_Anny_S_B_W21_W44_Moving_Boundary_Chaos
tools=$lab/LengthTransfer
root=Artifacts/VisualWardrobe
ax=$root/2026-12-20_18-33-22Z_V08_2_Anny_L_W21_W22_W44_Axial_Transfer_Chaos
libs=Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs
py=.venv-anny/bin/python
fit=$root/2026-12-20_15-58-47Z_V04_4_L_Anny_Capacity_Pressure_Release_and_Hold
export PYTHONPATH="$PWD/$lab/SkirtContact:$PWD/$lab/ClothSurface:$PWD/$lab/MovingBoundary:$PWD/$fit/libs:$PWD/$lab/FrictionPressure:$PWD/$tools:$PWD/$lab/CloseFit:$PWD/$libs"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 OMP_THREAD_LIMIT=1 RAYON_NUM_THREADS=1
c5=$root/2026-12-20_19-54-48Z_V08_5_Anny_S_B_T_Fit_and_Cloth_Motion
inputs() {
    sha256sum "$here"/*.{py,sh} Source/TRP/Private/FittingRoom/{FrameStudyBridge.h,FreeClothStudy.cpp,SurfacePlayback.cpp} \
        "$lab"/SkirtContact/{kernels,device}.py "$lab"/ClothSurface/{evaluate,area,lite,finish,cloth_filter}.py \
        "$lab"/MovingBoundary/{renewal,measure_boundary}.py "$lab"/FrictionPressure/{pressure,cases}.py \
        "$tools"/{editor.sh,tracks.py,axial_markers.py} "$lab"/CloseFit/{fit_surface,model}.py \
        "$h"/{inputs.sha256,outputs.sha256} "$c5"/{inputs.sha256,outputs.sha256} "$ax"/{inputs.sha256,outputs.sha256,prepared.sha256} \
        "$ax"/tracks/W{21,44}_{S,B,T}_*/matrices.npy "$ax"/batch/input/W{21,44}_{S,B,T}_base/{full.mesh,all.body} \
        "$h"/room/W{21,44}_{S,B}_band/{sf7.bin,support.bin,fabric.txt} \
        "$h"/second_room/W44_B_renew{normal,drop}/{sf7.bin,support.bin,fabric.txt} \
        "$c5"/room/W{21,44}_T_band/{sf7.bin,support.bin,fabric.txt} "$c5"/W21_{S,B,T}_offset.npy
}
outputs() {
    (cd "$1"
     sha256sum base hardware.txt worker.log main/{plan.txt,run.log,*.bin,*.csv,*.solver,*.npy} *.csv >outputs.sha256
     if [[ -d timing ]]; then
         sha256sum timing/{timing-only,worker.log,main/{plan.txt,run.log,*.bin,*.csv,*.solver,*.npy},*.csv} >>outputs.sha256
     fi
     sha256sum --quiet -c outputs.sha256)
}
audit() {
    "$py" "$here/inspect_frame.py" "$1" "$ax" "$h" "$c5" >"$1/inspect.log" 2>&1
    "$py" "$here/inspect_frame.py" "$1" "$ax" "$h" "$c5" replay >"$1/replay.log" 2>&1
    "$py" "$here/results.py" "$1" | tee "$1/results.log"
}
repeat() {
    local target=$1/timing
    mkdir "$target"
    touch "$target/timing-only"
    "$here/editor.sh" "$target" "$ax" "$h" "$c5" >"$target/editor.log" 2>&1
}
case ${1:-run} in
    inputs) inputs; exit ;;
    outputs) outputs "$2"; exit ;;
    audit) audit "$2"; exit ;;
    repeat) repeat "$2"; exit ;;
    run) ;;
    *) exit 2 ;;
esac
out=$(realpath "$(trp_result_directory "$root" V09_1_Anny_S_B_T_UE_Chaos_Frame_Pipeline)")
echo "$out"
git rev-parse HEAD >"$out/base"
inputs >"$out/inputs.sha256"
sha256sum --quiet -c "$out/inputs.sha256"
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv >"$out/hardware.txt"
"$here/editor.sh" "$out" "$ax" "$h" "$c5" >"$out/editor.log" 2>&1
repeat "$out"
audit "$out"
audit "$out/timing"
outputs "$out"
