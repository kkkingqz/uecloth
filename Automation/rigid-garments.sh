#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/result-directory.sh
out=$(trp_result_directory "$PWD/Artifacts/GarmentArchitecture" R1_Anny_A_Kinematic_Arm_and_Shirt_Full_Gravity)
echo "$out"
exec >"$out/series.log" 2>&1
sha256sum Binaries/Linux/libUnrealEditor-TRP.so >"$out/module.sha256"
base=$(realpath Artifacts/FittedShirt/2026-12-14_19-36-05Z_*)
cuff=$(cat Artifacts/SkinVolume/2026-12-14_19-51-59Z_*/base.txt)
grid=$(realpath Artifacts/FittedShirt/2026-12-14_18-22-30Z_*)
sleeves(){
    ./Automation/timed-sleeve.sh "$out" fixed rigid
    g++ -std=c++17 -O3 -fopenmp Automation/tube-check.cpp -o "$out/tube-check"
    .venv-anny/bin/python Automation/tube-check.py "$out" fixed
}
shirts(){
    local mode=$1 options
    for pose in Hold Motion;do
        options='-TRPRigidBody -TRPTissueProbe -TRPMassFloor=.00000001 -TRPSkinDensity=.7 -TRPShirtFriction=.25 -TRPShirtCarry=.12 -TRPGravity -TRPGravityStart=60 -TRPGravityRamp=30 -TRPShirtSubstep'
        if [[ $mode == Chaos ]];then options+=' -TRPObserveStretch'
        else options+=' -TRPSweepMM=.5 -TRPSweepRefine';fi
        if [[ $pose == Hold ]];then options+=' -TRPStaticFit -TRPHoldFrames=300'
        else options+=' -TRPHoldFrames=0';fi
        for size in 100 116;do echo "$pose-A-$size-sport $options";done
    done >"$out/$mode.txt"
    TRP_STUDY_NAME="R1_Anny_Kinematic_Shirt_${mode}" ./Automation/combined-study.sh "$grid" "$base" "$cuff" \
        <"$out/$mode.txt" >"$out/$mode.path"
}
sleeves & pid=$!
shirts Chaos & pure=$!
shirts Limited & limited=$!
status=0
for p in "$pid" "$pure" "$limited";do wait "$p" || status=1;done
# Preserve the nonzero solver exit, but analyze the recorded prefix when available.
OPENBLAS_NUM_THREADS=1 .venv-anny/bin/python Automation/rigid-shirts.py "$out" "$grid"
.venv-anny/bin/python Automation/panel-strain.py "$grid" "$out"
exit "$status"
