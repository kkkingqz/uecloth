#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
root=Artifacts/VisualWardrobe
lab=Experiments/VisualWardrobe
here=$lab/MotionStream
pack=$root/2026-12-20_13-03-24Z_V02_5_Frame_Pacing_and_New_Motion/pack
rigs=$root/2026-12-20_11-14-09Z_V02_1_Bare_B_S_T_Gravity_and_Inertia
profiles=$root/2026-12-20_16-55-45Z_V06_1_Anny_Nine_Profiles_Root_Steps_and_Foot_Support
sourceRig=$root/2026-12-20_09-03-23Z_V01_1_Anny_B_S_T_Rest_Skeleton
export PYTHONPATH="$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=6
py=.venv-anny/bin/python
manifest() {
    sha256sum "$here"/*.{py,sh} "$lab"/{Retarget/{prepare_tracks.py,measure.py,replay.sh},MotionHistory/prepare.py} \
        "$lab"/{BodyVariants/{editor.sh,compare.py,export_variants.py},Body/dense_motion.py,TissueLab/editor.sh} \
        "$lab"/{TissueMotion/{surface_pairs.cpp,observations.py,check_contacts.py},Reserve/{motion,sections}.py} \
        "$lab"/{ContactMotion/layers.py,MovingContact/slide.py,Coverage/{bands,measure}.py} \
        "$lab"/{StaticCompression/{series,geometry}.py,CompressionSources/{spread,common}.py} \
        Experiments/{BakedWardrobe/motions.py,TissueKinematics/prepare.py,GarmentRelease/contacts.cpp} \
        Automation/{triangle-tree.h,triangle-pairs.h} Source/TRP/{TRP.cpp,TRP.Build.cs,Private/{BodyVariants.cpp,RetargetStudy.h,TissueLab/*}} \
        "$pack"/*.{txt,bin} "$rigs"/{S,B,T}/{rig,Reserve}.npz \
        "$profiles"/input/{bones.txt,input.bin,profiles.txt,*/body.bin} "$sourceRig"/S/bind_cm.npz
}
outputs() {
    (cd "$1"; sha256sum input/motion.bin segments.csv stance.npy results.sha256 parts/* \
        {whole,alias,jump}/* {parts,whole,alias,control,jump}-run/*.csv parts-run/*.bin metrics/*.csv)
}
if [[ ${1:-} == manifest ]]; then manifest; exit; fi
if [[ ${1:-} == outputs ]]; then outputs "$2"; exit; fi
out=$(trp_result_directory "$PWD/$root" V06_4_Anny_Gait_Transitions_and_Shared_Motion)
echo "$out"
exec >"$out/run.log" 2>&1
git rev-parse HEAD >"$out/base"
manifest >"$out/inputs.sha256"
"$py" "$here/author.py" "$sourceRig" "$profiles" "$out" >"$out/plan.log"
./Automation/build.sh >"$out/build.log" 2>&1
./Automation/smoke.sh >"$out/smoke.log" 2>&1
"$lab/Retarget/replay.sh" "$out" > "$out/retarget.log" 2>&1
"$py" "$here/stream.py" "$out" "$pack" > "$out/pack.log"
"$py" "$here/gait.py" "$sourceRig" "$out" "$out/metrics" >"$out/gait.log"
"$here/evaluate.sh" "$out" >"$out/evaluate.log" 2>&1
"$py" "$here/jump.py" "$out"
"$here/jump.sh" "$out" >"$out/jump-test.log" 2>&1
"$py" "$here/review.py" "$out" "$out/metrics" >"$out/review.log"
g++ -std=c++17 -shared -fopenmp -fPIC -O3 -IAutomation -IExperiments/GarmentRelease \
    "$lab/TissueMotion/surface_pairs.cpp" -o "$out/contacts.so"
"$py" "$here/surfaces.py" "$out" "$rigs" > "$out/surfaces.log"
outputs "$out" >"$out/outputs.sha256"
sha256sum --quiet -c "$out/inputs.sha256"
echo complete
