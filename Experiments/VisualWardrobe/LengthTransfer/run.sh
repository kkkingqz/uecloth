#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
lab=Experiments/VisualWardrobe
here=$lab/LengthTransfer
root=Artifacts/VisualWardrobe
rigs=$root/2026-12-20_11-14-09Z_V02_1_Bare_B_S_T_Gravity_and_Inertia
pack=$root/2026-12-20_17-34-24Z_V06_4_Anny_Gait_Transitions_and_Shared_Motion
fit=$root/2026-12-20_15-58-47Z_V04_4_L_Anny_Capacity_Pressure_Release_and_Hold
patterns=$root/2026-12-20_15-01-35Z_V04_1_L_Pattern_Resources_and_Anny_Stand/primary
sf=Experiments/BakedWardrobe/SideFX
py=.venv-anny/bin/python
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 OMP_THREAD_LIMIT=1
export PYTHONPATH="$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs"
source_pack=$root/2026-12-20_13-03-24Z_V02_5_Frame_Pacing_and_New_Motion/pack
room=Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/Room
export PYTHONPATH="$PWD/$lab/CloseFit:$PYTHONPATH"
manifest() {
    sha256sum "$here"/*.{sh,py} "$lab"/CloseFit/*.py "$lab"/{MotionStream/{feed,stream},MotionHistory/prepare,ContactMotion/layers,MovingContact/slide}.py \
        "$lab"/{Coverage/bands,CompressionSources/spread,StaticCompression/{geometry,series},Reserve/{motion,sections}}.py \
        "$lab"/{TissueMotion/{observations,check_contacts},BodyVariants/compare,Body/dense_motion}.py \
        "$lab"/{FitCapacity/inputs,FitMeasures/measures,PatternResource/fit_inputs,GarmentTransfer/{transfer,anchors,study}}.py \
        "$sf"/{AdaptiveCore/audit.cpp,BodyRig/clearance.cpp} Experiments/GarmentRelease/contacts.cpp \
        Automation/{shirt-placement.cpp,triangle-tree.h,triangle-pairs.h} "$rigs"/{S,B,T}/{rig,Reserve}.npz \
        "$root"/2026-12-20_14-20-23Z_V03_4_Anny_Travelling_Pressure_and_Slip/inspect.so \
        "$root"/2026-12-20_15-44-47Z_V04_3_L_Critical_Measures_and_Sparse_States/geometry.so \
        "$patterns"/{W21,W44}/pattern.{json,npz} "$fit"/fit/{W21,W44}_{S,B,T}_{none,press}.npz \
        "$fit"/local/W21_S_{none,press}_return.npz "$pack"/{segments.csv,parts/*,parts-run/*.bin} \
        "$source_pack"/* "$room"/{S,B,T}/{W21,W44}/support.bin \
        Source/TRP/{Private/FittingRoom/{FreeClothStudy,SurfacePlayback,SurfaceChaos}.cpp,Public/Garment/PatternCloth.h} \
        "$lab"/{PatternResource/resource_pattern.py,FreeCloth/{assets,review}.py,TissueLab/editor.sh} \
        Experiments/BakedWardrobe/motions.py "$sf"/PatternShowcase/patterns.py \
        Patterns/Womenswear/{garments/W22,fabrics}.json
}
analyse() {
    "$py" "$here/axial_results.py" "$1" >"$1/measure.log" 2>&1
    "$py" "$here/tables.py" "$1"
}
outputs() {
    (cd "$1"
     sha256sum base source/route.txt stream/* sleeve.npz tracks/*/* room/*/{fabric,clips}.txt \
         room/*_base/{support,sf7}.bin batch/input/*_base/* isolation/input/*/* \
         {batch,isolation,confirm}/{plan.txt,run.log,*.bin,*.csv} stage/*.npz metrics/*.csv >outputs.sha256
     sha256sum --quiet -c outputs.sha256)
}
case ${1:-run} in
    inputs) manifest; exit ;;
    analyse) analyse "$2"; exit ;;
    outputs) outputs "$2"; exit ;;
    run) ;;
    *) exit 2 ;;
esac
out=$(realpath "$(trp_result_directory "$root" V08_2_Anny_L_W21_W22_W44_Axial_Transfer_Chaos)")
echo "$out"
git rev-parse HEAD >"$out/base"
mkdir "$out"/{source,metrics,tracks,stage}
manifest >"$out/inputs.sha256"
sha256sum --quiet -c "$out/inputs.sha256"
ln -s "$PWD/$source_pack"/* "$out/source/"
printf '%s\n' 'reset arms_up' 'reset bend' 'reset elbow' >"$out/source/route.txt"
./Automation/build.sh >"$out/build.log" 2>&1
./Automation/smoke.sh >"$out/smoke.log" 2>&1
"$lab/TissueLab/editor.sh" "$out/source" check "$out/stream" -TRPMotionStream -TRPStreamLayers >"$out/stream.log" 2>&1
for part in tracks sleeve axial_room isolation confirm axial_markers; do
    "$py" "$here/$part.py" "$out" >"$out/$part.log" 2>&1
done
for batch in batch isolation confirm; do
    "$here/editor.sh" "$out/$batch" "$out/room" >"$out/$batch.log" 2>&1
done
analyse "$out"
outputs "$out"
