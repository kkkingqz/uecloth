#!/usr/bin/env bash
# Reproduce the V08.4 moving boundary study. No packaging or remote provider.
set -euo pipefail
umask 077
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
lab=Experiments/VisualWardrobe
here=$lab/MovingBoundary
fp=Artifacts/VisualWardrobe/2026-12-20_19-09-44Z_V08_3_Anny_S_B_L_Skin_Friction_and_Pressure_Transfer
tools=$lab/LengthTransfer
root=Artifacts/VisualWardrobe
ax=$root/2026-12-20_18-33-22Z_V08_2_Anny_L_W21_W22_W44_Axial_Transfer_Chaos
libs=Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs
py=.venv-anny/bin/python
export PYTHONPATH="$PWD/$lab/FrictionPressure:$PWD/$tools:$PWD/$lab/CloseFit:$PWD/$libs"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 OMP_THREAD_LIMIT=1

inputs() {
    "$lab/FrictionPressure/run.sh" inputs
    sha256sum "$here"/*.{py,sh} "$fp"/baseflow/W21_{S,B}_{normal,drop}_{rest,bend}.{csv,bin} \
        "$fp"/edge/W44_{S,B}_{normal,drop}_{rest,squat}.{csv,bin}
}
outputs() {
    (cd "$1"
     sha256sum base prepared/*/*.npy {room,second_room}/{wardrobe.txt,*/*.{txt,bin}} \
        stage/{*.npz,*normal.csv,*drop.csv} {main,second}/{plan.txt,run.log,*.csv,*.bin,*.solver} \
        metrics/*.csv >outputs.sha256
     sha256sum --quiet -c outputs.sha256)
}
analyse() {
    for group in main second; do
        "$py" "$here/measure_boundary.py" "$1" "$ax" "$group" >"$1/measure-$group.log" 2>&1
    done
    "$py" "$here/summary_boundary.py" "$1"
    "$py" "$here/partition.py" "$1" "$ax"
}
case ${1:-run} in
    inputs) inputs; exit ;;
    outputs) outputs "$2"; exit ;;
    analyse) analyse "$2"; exit ;;
    run) ;;
    *) exit 2 ;;
esac
out=$(realpath "$(trp_result_directory "$root" V08_4_Anny_S_B_W21_W44_Moving_Boundary_Chaos)")
echo "$out"
git rev-parse HEAD >"$out/base"
mkdir "$out"/{metrics,prepared,stage}
inputs >"$out/inputs.sha256"
sha256sum --quiet -c "$out/inputs.sha256"
./Automation/build.sh >"$out/build.log" 2>&1
./Automation/smoke.sh >"$out/smoke.log" 2>&1
"$py" "$here/guide.py" "$out" "$ax" >"$out/guide.log" 2>&1
"$py" "$here/boundary_room.py" "$out" "$ax" >"$out/room.log" 2>&1
"$tools/editor.sh" "$out/main" "$out/room" >"$out/main.log" 2>&1
"$py" "$here/renewal.py" "$out" "$ax" "$fp" >"$out/renewal.log" 2>&1
"$tools/editor.sh" "$out/second" "$out/second_room" >"$out/second.log" 2>&1
analyse "$out"
outputs "$out"
