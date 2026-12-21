#!/usr/bin/env bash
# Reproduce the V08.3 editor experiments. No packaging or remote provider.
set -euo pipefail
umask 077
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
lab=Experiments/VisualWardrobe
here=$lab/FrictionPressure
tools=$lab/LengthTransfer
root=Artifacts/VisualWardrobe
ax=$root/2026-12-20_18-33-22Z_V08_2_Anny_L_W21_W22_W44_Axial_Transfer_Chaos
libs=Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs
py=.venv-anny/bin/python
export PYTHONPATH="$PWD/$tools:$PWD/$lab/CloseFit:$PWD/$libs"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 OMP_THREAD_LIMIT=1

inputs() {
    "$tools/run.sh" inputs
    sha256sum "$here"/*.{py,sh} "$ax"/{source/*,stream/{S,B}_stream.bin,room/wardrobe.txt} \
        "$ax"/room/{W21,W44}_{S,B}_base/{support.bin,sf7.bin,fabric.txt,clips.txt} \
        "$ax"/batch/input/{W21,W44}_{S,B}_base/* "$ax"/fit/{W21,W44}_{S,B}_{none,press}.npz \
        "$ax"/tracks/{W21_{S,B}_bend,W44_{S,B}_squat}/{skin,guide,slide,matrices}.npy
}
outputs() {
    (cd "$1"
     sha256sum base edge/room/W44_*/support.bin maps/*/* {changed,transition}/room/{wardrobe.txt,*/*.bin} \
         {baseflow,changed,transition,repeat,edge}/{plan.txt,*.csv,*.bin} metrics/*.csv >outputs.sha256
     sha256sum --quiet -c outputs.sha256)
}
analyse() {
    for group in baseflow changed transition repeat edge; do
        "$py" "$here/contact_results.py" "$1" "$ax" "$group" > "$1/metrics-$group.log" 2>&1
        "$py" "$here/material_motion.py" "$1" "$ax" "$group" > "$1/carry-$group.log" 2>&1
    done
    "$py" "$here/report.py" "$1"
}
case ${1:-run} in
    inputs) inputs; exit ;;
    outputs) outputs "$2"; exit ;;
    analyse) analyse "$2"; exit ;;
    run) ;;
    *) exit 2 ;;
esac
out=$(realpath "$(trp_result_directory "$root" V08_3_Anny_S_B_L_Skin_Friction_and_Pressure_Transfer)")
echo "$out"
git rev-parse HEAD >"$out/base"
mkdir "$out"/{metrics,baseflow,changed,transition,repeat}
inputs >"$out/inputs.sha256"
sha256sum --quiet -c "$out/inputs.sha256"
./Automation/build.sh >"$out/build.log" 2>&1
./Automation/smoke.sh >"$out/smoke.log" 2>&1
"$py" "$here/pressure.py" "$out" "$ax" >"$out/pressure.log" 2>&1
for group in baseflow changed transition repeat edge; do
    if [[ $group == edge ]]; then
        "$py" "$here/waist_edge.py" "$out" "$ax"
    else
        "$py" "$here/cases.py" "$out/$group" "$ax"
    fi
    room=$ax/room
    if [[ $group == changed || $group == transition || $group == edge ]]; then room=$out/$group/room; fi
    "$tools/editor.sh" "$out/$group" "$room" >"$out/$group.log" 2>&1
done
analyse "$out"
outputs "$out"
