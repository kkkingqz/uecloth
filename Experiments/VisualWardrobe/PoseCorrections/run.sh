#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
source Automation/result-directory.sh
base=Artifacts/VisualWardrobe
src=$base/2026-12-20_16-55-45Z_V06_1_Anny_Nine_Profiles_Root_Steps_and_Foot_Support
py=$PWD/.venv-anny/bin/python
export PYTHONPATH=$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
manifest() {
    sha256sum Experiments/VisualWardrobe/PoseCorrections/*.{cpp,py,sh} \
        Experiments/VisualWardrobe/{Reserve/motion.py,BodyVariants/{compare,export_variants}.py,Body/dense_motion.py} \
        Experiments/{BakedWardrobe/motions.py,GarmentRelease/contacts.cpp} \
        Source/TRP/{TRP.cpp,TRP.Build.cs,Private/PoseCorrectionStudy.cpp} \
        "$src"/{tracks.csv,input/input.bin,input/bones.txt,input/profiles.txt,check/*/mesh.bin,check/*/mesh.bin.motion}
}
if [[ ${1:-} == manifest ]]; then manifest; exit; fi
out=$(trp_result_directory "$PWD/$base" V06_2_Guided_Knee_Elbow_RBF_and_Pose_Assets)
echo "$out"
exec >"$out/run.log" 2>&1
git rev-parse HEAD >"$out/base"
manifest >"$out/inputs.sha256"
"$py" "$here/poses.py" "$src" "$out/check"
"$py" "$here/poses.py" "$src" "$out/wide" --twist
g++ -shared -fPIC -O3 -std=c++17 -IAutomation -IExperiments/GarmentRelease "$here/self.cpp" -o "$out/self.so"
./Automation/build.sh >"$out/build.log" 2>&1
./Automation/smoke.sh >"$out/smoke.log" 2>&1
"$here/evaluate.sh" "$out"
"$py" "$here/review.py" "$src" "$out" "$out/metrics"
"$py" "$here/verify.py" "$src" "$out/metrics"
(cd "$out"; sha256sum {check,wide}/*.bin metrics/*.{npz,csv} > results.sha256)
sha256sum --quiet -c "$out/inputs.sha256"
echo complete
