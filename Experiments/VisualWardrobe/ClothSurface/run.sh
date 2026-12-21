#!/usr/bin/env bash
# Reproduce the V08.5 cloth surface study. No packaging or remote provider.
set -euo pipefail
umask 077
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
lab=Experiments/VisualWardrobe
here=$lab/ClothSurface
h=Artifacts/VisualWardrobe/2026-12-20_19-32-18Z_V08_4_Anny_S_B_W21_W44_Moving_Boundary_Chaos
tools=$lab/LengthTransfer
root=Artifacts/VisualWardrobe
ax=$root/2026-12-20_18-33-22Z_V08_2_Anny_L_W21_W22_W44_Axial_Transfer_Chaos
libs=Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs
py=.venv-anny/bin/python
fit=$root/2026-12-20_15-58-47Z_V04_4_L_Anny_Capacity_Pressure_Release_and_Hold
export PYTHONPATH="$PWD/$lab/MovingBoundary:$PWD/$fit/libs:$PWD/$lab/FrictionPressure:$PWD/$tools:$PWD/$lab/CloseFit:$PWD/$libs"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 OMP_THREAD_LIMIT=1 RAYON_NUM_THREADS=1
inputs() {
    sha256sum "$here"/*.{py,sh} "$lab"/MovingBoundary/*.py "$lab"/FitCapacity/{support,static_fit,envelope}.py \
        "$lab"/GarmentTransfer/interiors.py "$root"/2026-12-20_15-44-47Z_V04_3_L_Critical_Measures_and_Sparse_States/locate.so \
        "$fit"/libs/clarabel/*.so "$h"/{inputs.sha256,outputs.sha256,room/W21_S_base/{support.bin,clips.txt,sf7.bin}} \
        "$ax"/{stream/T_stream.bin,room/{W21,W44}_T_base/{support.bin,fabric.txt},batch/input/{W21,W44}_T_base/*} \
        "$ax"/{fit/{W21,W44}_T_{none,press}.npz,tracks/{W21_T_bend,W44_T_squat}/{skin,guide,slide,matrices}.npy} \
        "$h"/room/{W21,W44}_{S,B}_band/sf7.bin "$h"/second_room/{W21,W44}_{S,B}_renew{normal,drop}/sf7.bin \
        "$h"/main/{W21,W44}_{S,B}_band_{normal,drop}_{rest,move}.{csv,bin} \
        "$h"/second/{W21,W44}_{S,B}_renew_{normal,drop}_{rest,move}.{csv,bin}
}
outputs() {
    (cd "$1"
     sha256sum base *_offset.npy prepared/*/*.npy room/*_T_band/{*.txt,*.bin} main/{plan.txt,run.log,*.csv,*.bin} \
        stage/*.npy final/*.npy metrics/*.csv >outputs.sha256
     sha256sum --quiet -c outputs.sha256)
}
analyse() {
    for group in primary third feedback; do
        "$py" "$here/evaluate.py" "$1" "$h" "$ax" "$group" >"$1/$group-eval.log" 2>&1
    done
    "$py" "$here/equip.py" "$1" "$h" "$ax" >"$1/equip.log" 2>&1
    "$py" "$here/finish.py" "$1" "$h" "$ax" >"$1/finish-all.log" 2>&1
    "$py" "$here/tables.py" "$1" "$h"
    "$py" "$here/area.py" "$1" "$h"
    "$py" "$here/replay.py" "$1" "$h" "$ax"
    "$py" "$here/lite.py" "$1" "$h" "$ax" >"$1/lite.log" 2>&1
    "$py" "$here/lite.py" "$1" "$h" "$ax" local >"$1/local.log" 2>&1
    "$py" "$here/lite_table.py" "$1"
}
case ${1:-run} in
    inputs) inputs; exit ;;
    outputs) outputs "$2"; exit ;;
    analyse) analyse "$2"; exit ;;
    run) ;;
    *) exit 2 ;;
esac
out=$(realpath "$(trp_result_directory "$root" V08_5_Anny_S_B_T_Fit_and_Cloth_Motion)")
echo "$out"
git rev-parse HEAD >"$out/base"
mkdir "$out"/{metrics,stage,final}
inputs >"$out/inputs.sha256"
sha256sum --quiet -c "$out/inputs.sha256" "$h/inputs.sha256"
"$py" "$here/third.py" "$out" "$ax" "$h" >"$out/third.log" 2>&1
./Automation/build.sh >"$out/build.log" 2>&1
./Automation/smoke.sh >"$out/smoke.log" 2>&1
"$tools/editor.sh" "$out/main" "$out/room" >"$out/main.log" 2>&1
analyse "$out"
outputs "$out"
