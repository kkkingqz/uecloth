#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
source Automation/result-directory.sh
root=Artifacts/VisualWardrobe
src=$root/2026-12-20_09-03-23Z_V01_1_Anny_B_S_T_Rest_Skeleton
profiles=$root/2026-12-20_10-29-11Z_V01_4_Anny_Profile_Transfer_Bounds
export PYTHONPATH="$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
py=$PWD/.venv-anny/bin/python

manifest() {
    sha256sum Experiments/VisualWardrobe/Retarget/*.{sh,py} \
      Experiments/VisualWardrobe/{BodyVariants/{editor.sh,compare.py,export_variants.py},Body/dense_motion.py} \
      Source/TRP/{TRP.cpp,TRP.Build.cs,Private/BodyVariants.cpp,Private/RetargetStudy.h} \
      Experiments/BakedWardrobe/motions.py \
      "$profiles"/{ControlTrial/,}Precision16/Editor/{bones.txt,input.bin,profiles.txt,*/body.bin} \
      "$src"/S/{bind_cm,stand,walk,wide_step,bend,turn,arms_up,elbow,leg_out,squat,sit,bend_arms}.npz
}

references() {
    sha256sum "$src"/{T,B}/{bind_cm,stand,walk,wide_step,bend,turn,arms_up,elbow,leg_out,squat,sit,bend_arms}.npz \
      "$profiles"/{Mid,Sport,Wide,Deep,Compact,Lean}/{bind_cm,stand,walk,wide_step,bend,turn,arms_up,elbow,leg_out,squat,sit,bend_arms}.npz
}

case ${1:-full} in
    manifest) manifest; exit ;;
    references) references; exit ;;
    full) ;;
    *) exit 2 ;;
esac
out=$(trp_result_directory "$PWD/$root" V06_1_Anny_Nine_Profiles_Root_Steps_and_Foot_Support)
echo "$out"
exec >"$out/run.log" 2>&1
git rev-parse HEAD >"$out/base"
manifest >"$out/inputs.sha256"
"$py" "$here/prepare_tracks.py" "$src" "$profiles" "$out" >"$out/prepare.log" 2>&1
(cd "$out/input"; sha256sum *.bin *.txt */body.bin >../pack.sha256)
./Automation/build.sh >"$out/build.log" 2>&1
./Automation/smoke.sh >"$out/smoke.log" 2>&1
"$here/replay.sh" "$out"
"$here/test_stream.sh" "$out" >"$out/isolate.log" 2>&1
references >"$out/references.sha256"
"$py" "$here/measure.py" "$src" "$profiles" "$out" "$out/metrics" >"$out/measure.log" 2>&1
sha256sum --quiet -c "$out/inputs.sha256"
sha256sum --quiet -c "$out/references.sha256"
echo complete
