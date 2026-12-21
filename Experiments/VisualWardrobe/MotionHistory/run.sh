#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
lab=Experiments/VisualWardrobe
here=$lab/MotionHistory
vw=Artifacts/VisualWardrobe
bw=Artifacts/BakedWardrobe
retarget=$vw/2026-12-20_16-55-45Z_V06_1_Anny_Nine_Profiles_Root_Steps_and_Foot_Support
editor=$vw/2026-12-20_10-29-11Z_V01_4_Anny_Profile_Transfer_Bounds/ControlTrial/Precision16/Editor
pack=$vw/2026-12-20_13-03-24Z_V02_5_Frame_Pacing_and_New_Motion/pack
motion=$vw/2026-12-20_11-14-09Z_V02_1_Bare_B_S_T_Gravity_and_Inertia
replay=$bw/2026-12-19_14-52-05Z_P1_6_Tee_A01_External_Caches_UE
p0=$bw/2026-12-17_09-43-46Z_P0_Anny_B_S_T_60Hz
py=.venv-anny/bin/python
export PYTHONPATH=$PWD/$bw/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
manifest() {
    sha256sum "$here"/*.{py,sh} "$lab"/{TissueMotion/observations.py,TissueLab/editor.sh} \
        Source/TRP/{TRP.cpp,TRP.Build.cs,Private/TissueLab/*} \
        "$pack"/*.{txt,bin} "$retarget"/{tracks.csv,check/{S,B,T}/mesh.bin{,.motion}} \
        "$editor"/{S,B,T}/mesh.bin "$motion"/{S,B,T}/{rig.npz,targets.npz,reference/{trajectory,drive}.npz} \
        "$replay"/{index.json,readback.bin} "$p0"/{patterns/G1.npz,{S,B,T}/arms_up.npz} \
        Experiments/BakedWardrobe/{CacheReplay/{pose_history,cache}.py,Tee/common.py} \
        Docs/Reports/BakedWardrobe/P1_6/pose_history.csv
}
if [[ ${1:-} == manifest ]]; then manifest; exit; fi
out=$(trp_result_directory "$PWD/$vw" V06_3_Anny_SBT_Pose_Speed_and_Motion_History)
echo "$out"
exec >"$out/run.log" 2>&1
git rev-parse HEAD >"$out/base"
manifest >"$out/inputs.sha256"
for b in S B T; do cmp "$editor/$b/mesh.bin" "$retarget/check/$b/mesh.bin"; done
"$py" "$here/prepare.py" "$retarget" "$pack" "$out/pack" >"$out/prepare.log"
./Automation/build.sh >"$out/build.log" 2>&1
./Automation/smoke.sh >"$out/smoke.log" 2>&1
"$here/evaluate.sh" "$out" >"$out/series.log" 2>&1
"$py" Experiments/BakedWardrobe/CacheReplay/pose_history.py "$bw" "$replay" >"$out/p16.csv"
cmp "$out/p16.csv" Docs/Reports/BakedWardrobe/P1_6/pose_history.csv
"$py" "$here/review.py" "$out" "$motion" "$replay" "$out/final" >"$out/final.log"
(cd "$out"; sha256sum pack/* check/* final/*.csv p16.csv >results.sha256)
sha256sum --quiet -c "$out/inputs.sha256"
echo complete
