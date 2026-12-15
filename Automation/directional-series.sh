#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
out=$(realpath "${1:?directory containing directional grid}")
base=$(realpath Artifacts/FittedShirt/2026-12-14_19-36-05Z_*)
cuff=$(cat Artifacts/SkinVolume/2026-12-14_19-51-59Z_*/base.txt)
grid=$out/grid
sha256sum Binaries/Linux/libUnrealEditor-TRP.so >"$out/module.sha256"
trial(){
    local label=$1 width=$2 options
    options='-TRPRigidBody -TRPTissueProbe -TRPMassFloor=.00000001 -TRPSkinDensity=.7 -TRPShirtFriction=.25 -TRPShirtCarry=.12 -TRPGravity -TRPGravityStart=60 -TRPGravityRamp=30 -TRPShirtSubstep -TRPFitSubsteps'
    if [[ $label == *Chaos ]];then options+=' -TRPObserveStretch'
    else options+=' -TRPSweepMM=.5 -TRPSweepRefine';fi
    {
        echo "Hold-A-$width-sport $options -TRPStaticFit -TRPHoldFrames=300"
        echo "Motion-A-$width-sport $options -TRPHoldFrames=0"
    } >"$out/$label.txt"
    TRP_STUDY_NAME="Anny_A_Directional_Fit_${label}" ./Automation/combined-study.sh "$grid" "$base" "$cuff" \
        <"$out/$label.txt" >"$out/$label.path"
}
./Automation/tissue-bench.sh "$base/Shirts/A/Anny.trp" -TRPRigidCylinder -TRPT1Feedback >"$out/cylinder.path" &
pid=$!
for mode in Chaos Limited;do
    trial "$mode" 100 & ids+=($!)
    trial "Larger$mode" 116 & ids+=($!)
done
status=0
for p in "$pid" "${ids[@]}";do wait "$p" || status=1;done
OPENBLAS_NUM_THREADS=1 .venv-anny/bin/python Automation/rigid-shirts.py "$out" "$grid" >"$out/shirt-report.log"
exit "$status"
