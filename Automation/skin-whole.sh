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
    --motion|--elbow|--sleeve)
    variant=${2#--}
    mode=motion
    args=(-TRPMotion)
    angle=${3:-65}
    [[ $angle =~ ^[0-9]+([.][0-9]+)?$ ]] || exit 2
    controls=("$angle")
    if [[ $variant == sleeve ]]; then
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
if [[ ${variant:-} == elbow || ${variant:-} == sleeve ]]; then
    .venv-anny/bin/python Automation/arm-fit.py "$out" "$variant" "${prebend:-0}" "${takeup:-0}" "${shape:-arc}" | tee -a "$out/model.log"
fi
if [[ -n $profile ]]; then
    .venv-anny/bin/python Automation/body-stiffness.py "$out" | tee -a "$out/model.log"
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
    if [[ -n $profile ]]; then sha256sum regions.txt applied.txt; fi
    if [[ $mode == motion ]]; then sha256sum rig.npz; fi
) > "$out/SHA256SUMS"
