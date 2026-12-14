#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/ue-env.sh
source Automation/result-directory.sh
src=$(realpath "$1")
mode=whole
args=()
controls=()
profile=${TRP_SKIN_PROFILE:-}
suffix=""
case $profile in
    "") ;;
    uniform) suffix=_Uniform ;;
    regional) suffix=_Regional ;;
    *) suffix=_Custom ;;
esac
case ${2:-} in
    --motion|--elbow|--sleeve|--shirt)
    variant=${2#--}
    mode=motion
    args=(-TRPMotion)
    angle=${3:-65}
    [[ $angle =~ ^[0-9]+([.][0-9]+)?$ ]] || exit 2
    controls=("$angle")
    if [[ $variant == shirt ]]; then
        model=$(cat "$(cat "$src/input.txt")/profile.txt")
        [[ $model =~ ^[A-E]$ ]] || exit 2
        width=${4:-100}
        steps=${5:-4}
        thickness=${6:-0.20}
        [[ $width =~ ^([89][0-9]|1[01][0-9]|120)$ && $steps =~ ^[1-8]$ && $thickness =~ ^0[.][0-9]+$ ]] || exit 2
        profile=${profile:-regional}
        suffix=${suffix:-_Regional}
        bend=${7:-0.95}
        [[ $bend =~ ^0[.][0-9]+$ ]] || exit 2
        fabric=${TRP_FABRIC:-sport}
        [[ $fabric =~ ^(woven|cotton|stretch|sport)$ ]] || exit 2
        suffix="_${fabric}$suffix"
        case ${TRP_SHIRT_SOLVER:-frame} in
            frame) ;;
            substep) args+=(-TRPShirtSubstep); suffix="_Substep$suffix" ;;
            coupled) args+=(-TRPShirtSubstep -TRPShirtCouple); suffix="_Coupled$suffix" ;;
            stage-a|torso|torso-native)
                reference=$(.venv-anny/bin/python -c 'import numpy as np,sys
print(np.load(sys.argv[1])["labels"].tolist().index("spine02"))' "$src/topology.npz")
                args+=("-TRPShirtReference=$reference")
                if [[ $TRP_SHIRT_SOLVER == stage-a ]]; then
                    args+=(-TRPShirtCarry=.12 -TRPShirtFriction=.5 -TRPShirtDamping=.025 -TRPShirtEdge=.78)
                    suffix="_StageA$suffix"
                else
                    args+=(-TRPShirtSubstep -TRPShirtSkinDamping=.8 -TRPShirtDamping=.005)
                fi
                if [[ $TRP_SHIRT_SOLVER == torso ]]; then
                    args+=(-TRPShirtCouple)
                    suffix="_Torso$suffix"
                elif [[ $TRP_SHIRT_SOLVER == torso-native ]]; then
                    suffix="_TorsoNative$suffix"
                fi ;;
            *) echo "TRP_SHIRT_SOLVER must be frame, stage-a, substep, coupled, torso or torso-native" >&2; exit 2 ;;
        esac
        if [[ ${8:-} == untangle ]]; then args+=(-TRPUntangle); suffix="_Untangle$suffix"; fi
        args+=(-TRPShirt "-TRPShirtBend=$bend" "-TRPThickness=$thickness" "-TRPSubsteps=$steps")
        out=$(trp_result_directory "$PWD/Artifacts/FittedShirt" "Anny_${model}_Six_Panels_Width_${width}pct_Elbow_${angle}deg_${steps}Substeps_${thickness}cm_Bend${bend}${suffix}")
        cp Experiments/FittedShirt/{pattern,fabrics}.json "$out/"
    elif [[ $variant == sleeve ]]; then
        thickness=${4:-0.15}
        steps=${5:-2}
        prebend=${6:-0}
        takeup=${7:-0}
        shape=${8:-arc}
        [[ $shape == arc || $shape == corner || $shape == adaptive ]] || exit 2
        if [[ $shape == adaptive ]]; then args+=(-TRPAdaptive); fi
        cut=""
        [[ $takeup =~ ^([0-9]|1[0-9]|2[0-5])$ ]] || exit 2
        if ((takeup)); then cut="_${shape}_Shorter${takeup}mm"; fi
        [[ $prebend =~ ^[0-9]+$ ]] || exit 2
        [[ $thickness =~ ^0[.][0-9]+$ && $steps =~ ^[1-8]$ ]] || exit 2
        args+=(-TRPFullSleeve "-TRPThickness=$thickness" "-TRPSubsteps=$steps")
        out=$(trp_result_directory "$PWD/Artifacts/Elbow" "Anny_A_Fitted_Sleeve_40cm_Elbow_${angle}deg_Contact_${thickness}cm_${steps}Substeps_PatternPlus${prebend}deg${cut}${suffix}")
    elif [[ $variant == motion ]]; then
        out=$(trp_result_directory "$PWD/Artifacts/SkinMotion" "Anny_A_Bend_Twist_Arm_Leg_Three_Bands_Elbow_${angle}deg${suffix}")
    else
        out=$(trp_result_directory "$PWD/Artifacts/Elbow" "Anny_A_Corrected_Elbow_${angle}deg_${variant}${suffix}")
    fi
    ;;
    "")
    [[ -z $profile ]] || exit 2
    out=$(trp_result_directory "$PWD/Artifacts/SkinZones" "Anny_A_WholeBody_Waist_ChaosCloth_645mm")
    ;;
    *) exit 2 ;;
esac
if [[ -n $profile ]]; then
    args+=(-TRPRegionalDrive)
    case $profile in
        uniform) args+=(-TRPUniform) ;;
        regional) ;;
        *) args+=(-TRPCustom); cp -- "$profile" "$out/stiffness.txt" ;;
    esac
fi
echo "$out"
cp "$src"/{Anny.zones,Anny.trp,input.txt} "$out/"
.venv-anny/bin/python "Automation/skin-$mode.py" "$(cat "$out/input.txt")" "$out" "${controls[@]}" | tee "$out/model.log"
if [[ ${variant:-} == shirt ]]; then
    .venv-anny/bin/python Automation/arm-fit.py "$out" shirt | tee -a "$out/model.log"
    .venv-anny/bin/python Automation/shirt.py "$out" "$width" | tee -a "$out/model.log"
    g++ -std=c++17 -O3 -shared -fPIC Automation/shirt-placement.cpp -o "$out/place.so"
    g++ -std=c++17 -O3 -fopenmp Automation/shirt-intersections.cpp -o "$out/inspect"
    OMP_NUM_THREADS=1 .venv-anny/bin/python Automation/shirt-fit.py "$out" "$fabric" "$out" | tee -a "$out/model.log"
    if [[ ! -s "$out/fit.bin" || ${TRP_PREFIT_ONLY:-0} == 1 ]]; then
        (cd "$out"; sha256sum *.json *.bin shirt.npz > SHA256SUMS)
        if [[ ! -s "$out/fit.bin" ]]; then echo 'Посадка отклонена до запуска UE. Причина записана в fit.json.'; exit 3; fi
        exit 0
    fi
elif [[ ${variant:-} == elbow || ${variant:-} == sleeve ]]; then
    .venv-anny/bin/python Automation/arm-fit.py "$out" "$variant" "${prebend:-0}" "${takeup:-0}" "${shape:-arc}" | tee -a "$out/model.log"
fi
if [[ -n $profile ]]; then
    .venv-anny/bin/python Automation/body-stiffness.py "$out" | tee -a "$out/model.log"
fi
if [[ ${variant:-} == shirt && ${TRP_SHIRT_SOLVER:-} == stage-a ]]; then
    .venv-anny/bin/python Automation/shirt-motion-map.py "$out" 5
fi
timeout --kill-after=15s 300 "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" -game \
    "-TRPFit=$out/Anny.trp" "-TRPWhole=$out" "${args[@]}" -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog \
    -stdout -FullStdOutLogOutput -NoLogTimes -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache" \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" > "$out/run.log" 2>&1
grep -F TRP_WHOLE "$out/run.log"
grep -Fq TRP_WHOLE_COMPLETE "$out/run.log"
grep -Fq 'LogExit: Exiting.' "$out/run.log"
if grep -m4 -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:|too large dx size)' "$out/run.log"; then exit 1; fi
(
    cd "$out"
    sha256sum Anny.* *.bin *.raw
    if [[ ${variant:-} == shirt ]]; then sha256sum pattern.json fabrics.json fit.json seams.json shirt.npz; fi
    if [[ -n $profile ]]; then sha256sum regions.txt applied.txt; fi
    if [[ $mode == motion ]]; then sha256sum rig.npz; fi
) > "$out/SHA256SUMS"
if [[ ${variant:-} == shirt ]]; then
    (cd "$out"; OMP_NUM_THREADS=6 ./inspect belt.raw > hits.tmp; mv hits.tmp hits.csv)
    .venv-anny/bin/python Automation/shirt-report.py "$out" | tee "$out/report.txt"
    (cd "$out"; sha256sum hits.csv shirt-motion.csv motion.json report.txt >> SHA256SUMS)
fi
