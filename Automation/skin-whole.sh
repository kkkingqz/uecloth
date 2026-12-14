#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/ue-env.sh
source Automation/result-directory.sh
src=$(realpath "$1")
mode=whole
args=()
controls=()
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
        [[ $prebend =~ ^[0-9]+$ ]] || exit 2
        [[ $thickness =~ ^0[.][0-9]+$ && $steps =~ ^[1-8]$ ]] || exit 2
        args+=(-TRPFullSleeve "-TRPThickness=$thickness" "-TRPSubsteps=$steps")
        out=$(trp_result_directory "$PWD/Artifacts/Elbow" "Anny_A_Fitted_Sleeve_40cm_Elbow_${angle}deg_Contact_${thickness}cm_${steps}Substeps_PatternPlus${prebend}deg")
    elif [[ $variant == motion ]]; then
        out=$(trp_result_directory "$PWD/Artifacts/SkinMotion" "Anny_A_Bend_Twist_Arm_Leg_Three_Bands_Elbow_${angle}deg")
    else
        out=$(trp_result_directory "$PWD/Artifacts/Elbow" "Anny_A_Corrected_Elbow_${angle}deg_${variant}")
    fi
    ;;
    "")
    out=$(trp_result_directory "$PWD/Artifacts/SkinZones" "Anny_A_WholeBody_Waist_ChaosCloth_645mm")
    ;;
    *) exit 2 ;;
esac
echo "$out"
cp "$src"/{Anny.zones,Anny.trp,input.txt} "$out/"
.venv-anny/bin/python "Automation/skin-$mode.py" "$(cat "$out/input.txt")" "$out" "${controls[@]}" | tee "$out/model.log"
if [[ ${variant:-} == elbow || ${variant:-} == sleeve ]]; then
    .venv-anny/bin/python Automation/arm-fit.py "$out" "$variant" "${prebend:-0}" | tee -a "$out/model.log"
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
    if [[ $mode == motion ]]; then sha256sum rig.npz; fi
) > "$out/SHA256SUMS"
