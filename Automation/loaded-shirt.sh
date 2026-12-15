#!/usr/bin/env bash
# Per-case independent editor process, up to three at a time.
set -euo pipefail
cd "$(dirname "$0")/.."
out=$(realpath "${1:?result directory}")
group=${2:?stage}
base=$(realpath Artifacts/FittedShirt/2026-12-14_19-36-05Z_*)
cuff=$(cat Artifacts/SkinVolume/2026-12-14_19-51-59Z_*/base.txt)
grid=$(realpath Artifacts/FittedShirt/2026-12-14_18-22-30Z_*)
flags='-TRPTissueProbe -TRPMassFloor=.00000001 -TRPSkinDensity=.7 -TRPLayerOrder=1 -TRPShirtFriction=.25 -TRPShirtCarry=.12 -TRPTraceMotionLimit -TRPGravity -TRPGravityStart=60 -TRPGravityRamp=30 -TRPSweepMM=.5 -TRPSweepRefine'
mkdir "$out/$group"
case "$group" in
    RateBodice|RateFull)
        for rate in 1 2 4;do
            for b in A C;do
                echo "${group#Rate}$rate-$b-100-sport $flags -TRPStaticFit -TRPHoldFrames=300 -TRPPanelLoad -TRPShirtSubstep -TRPCorrections=$rate" >>"$out/$group/rate$rate.txt"
            done
        done ;;
    Panels|Matched)
        panel_trial(){
            echo "$2-$3-100-sport $flags -TRPStaticFit -TRPHoldFrames=300 -TRPPanelLoad" >>"$out/$group/$1.txt"
        }
        if [[ $group == Panels ]];then
            panel_trial first Sleeves A
            panel_trial first Bodice C
            panel_trial first Full A
            panel_trial second Bodice A
            panel_trial second Sleeves C
            panel_trial second Full C
            panel_trial third None A
            panel_trial third None C
        else
            for b in A C;do
                panel_trial "$b" EvenSleeves "$b"
                panel_trial "$b" EvenBodice "$b"
            done
        fi ;;
    Shoulder[AC]|Flex[AC]|ShoulderJoint[AC]|FlexJoint[AC])
        b=${group: -1}
        hold=300
        if [[ $group == Flex* ]];then
            hold=0
            grid="$out/direct/Elbow"
        fi
        joint=''
        if [[ $group == *Joint? ]];then joint=' -TRPShoulderJoint';fi
        modes=(Release Slide Area)
        for i in 0 1 2;do
            echo "${group%?}${modes[i]}-$b-100-sport $flags -TRPHoldFrames=$hold -TRPShoulderMode=$((i+1))$joint" >"$out/$group/${modes[i]}.txt"
        done ;;
    Free)
        # Same hold with Chaos constraints only. Keep the cap in fit.bin for offline measurement.
        for b in A C;do
            echo "$group-$b-100-sport ${flags/-TRPTraceMotionLimit/} -TRPObserveStretch -TRPHoldFrames=300" >"$out/$group/$b.txt"
        done ;;
    Bend|Turn|Elbow)
        grid="$out/direct/$group"
        for b in A C;do echo "$group-$b-100-sport $flags -TRPHoldFrames=0" >"$out/$group/$b.txt";done ;;
    Hold|Move)
        hold=0
        if [[ $group == Hold ]];then hold=300;fi
        for b in A C;do echo "$group-$b-100-sport $flags -TRPHoldFrames=$hold" >"$out/$group/$b.txt";done ;;
    Girth|Shape)
        grid="$out/${group,,}-cuts"
        i=0
        while read -r b width material; do
            echo "$group-$b-$width-$material $flags -TRPHoldFrames=0" >>"$out/$group/batch$((i%3)).txt"
            i=$((i+1))
        done <"$grid/ready.txt" ;;
    Fold)
        for variant in Original Untangle Soft; do
            extra=''
            if [[ $variant == Untangle ]];then extra=-TRPUntangle;fi
            if [[ $variant == Soft ]];then extra=-TRPShirtSoftStart;fi
            echo "$variant-E-100-sport $flags -TRPStaticFit $extra" >"$out/$group/$variant.txt"
        done ;;
    *) exit 2;;
esac
jobs=()
for batch in "$out/$group"/*.txt;do
    label=$(basename "$batch" .txt)
    TRP_STUDY_NAME="Anny_Loaded_Shirt_${group}_$label" ./Automation/combined-study.sh "$grid" "$base" "$cuff" <"$batch" >"${batch%.txt}.path" 2>"${batch%.txt}.err" &
    jobs+=("$!")
done
for pid in "${jobs[@]}";do wait "$pid" || true;done
for batch in "$out/$group"/*.txt;do
    f=$(cat "${batch%.txt}.path")
    cmp "$batch" "$f/inputs.txt"
    while read -r name rest;do
        if grep -q 'TRP_SHIRT_LIMIT unresolved' "$f/$name/run.log";then
            grep -qx "$name" "$f/failed.txt"
            test -s "$f/$name/partial.raw"
        else
            test -f "$f/$name/hits.csv"
            grep -q TRP_WHOLE_COMPLETE "$f/$name/run.log"
            (cd "$f/$name";sha256sum --quiet -c SHA256SUMS)
        fi
    done <"$batch"
done
