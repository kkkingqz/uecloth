#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
lab=Experiments/VisualWardrobe
here=$lab/CloseFit
root=Artifacts/VisualWardrobe
rigs=$root/2026-12-20_11-14-09Z_V02_1_Bare_B_S_T_Gravity_and_Inertia
pack=$root/2026-12-20_17-34-24Z_V06_4_Anny_Gait_Transitions_and_Shared_Motion
fit=$root/2026-12-20_15-58-47Z_V04_4_L_Anny_Capacity_Pressure_Release_and_Hold
patterns=$root/2026-12-20_15-01-35Z_V04_1_L_Pattern_Resources_and_Anny_Stand/primary
sf=Experiments/BakedWardrobe/SideFX
py=.venv-anny/bin/python
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 OMP_THREAD_LIMIT=1
export PYTHONPATH="$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs"
manifest() {
    sha256sum "$here"/*.{sh,py,cpp} "$lab"/{MotionStream/{feed,stream},MotionHistory/prepare,ContactMotion/layers,MovingContact/slide}.py \
        "$lab"/{Coverage/bands,CompressionSources/spread,StaticCompression/{geometry,series},Reserve/{motion,sections}}.py \
        "$lab"/{TissueMotion/{observations,check_contacts},BodyVariants/compare,Body/dense_motion}.py \
        "$lab"/{FitCapacity/inputs,FitMeasures/measures,PatternResource/fit_inputs,GarmentTransfer/{transfer,anchors,study}}.py \
        "$sf"/{AdaptiveCore/audit.cpp,BodyRig/clearance.cpp} Experiments/GarmentRelease/contacts.cpp \
        Automation/{shirt-placement.cpp,triangle-tree.h,triangle-pairs.h} "$rigs"/{S,B,T}/{rig,Reserve}.npz \
        "$root"/2026-12-20_14-20-23Z_V03_4_Anny_Travelling_Pressure_and_Slip/inspect.so \
        "$root"/2026-12-20_15-44-47Z_V04_3_L_Critical_Measures_and_Sparse_States/geometry.so \
        "$patterns"/{W09,W44}/pattern.{json,npz} "$fit"/fit/{W09,W44}_{S,B,T}_{none,press}.npz \
        "$fit"/{results.sha256,motion.csv,feedback.csv} "$pack"/{outputs.sha256,segments.csv,parts/*,parts-run/*.bin}
}
verify() {
    (cd "$pack"; grep -E '  (parts/|parts-run/.*bin$|segments.csv)' outputs.sha256 | sha256sum --quiet -c -)
    (cd "$fit"; grep -E '  (fit/(W09|W44)_._(none|press).npz|motion.csv)$' results.sha256 | sha256sum --quiet -c -)
}
results() {
    (cd "$1"; sha256sum metrics/*.csv cache/*.npy samples/* >outputs.sha256; sha256sum --quiet -c outputs.sha256)
}
case ${1:-run} in
    inputs) manifest; exit ;;
    verify) verify; exit ;;
    outputs) results "$2"; exit ;;
    run) ;;
    *) exit 2 ;;
esac
out=$(trp_result_directory "$root" V08_1_Anny_W44_W09_Pose_Pressure_Slip_and_Recovery)
echo "$out"
mkdir "$out"/{cache,samples,metrics}
exec >"$out/run.log" 2>&1
git rev-parse HEAD >"$out/base"
verify
manifest >"$out/inputs.sha256"
./Automation/build.sh >"$out/build.log" 2>&1
./Automation/smoke.sh >"$out/smoke.log" 2>&1
g++ -std=c++17 -O3 -fPIC -fopenmp -shared -IAutomation -IExperiments/GarmentRelease \
    -I"$sf/AdaptiveCore" "$here/check.cpp" -o "$out/check.so" >"$out/compile.log" 2>&1
for phase in route fit_surface check markers offsets summarize validate; do
    "$py" "$here/$phase.py" "$out" >"$out/$phase.log" 2>&1
done
results "$out"
echo complete
