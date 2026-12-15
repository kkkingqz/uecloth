#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/ue-env.sh
source Automation/result-directory.sh
if [[ ${2:-} == -TRPWaistLayer ]]; then
    out=$(trp_result_directory "$PWD/Artifacts/GarmentArchitecture" Anny_A_Waist_Regional_Belt)
    cp "${3#-TRPWaistData=}"/{waist.bin,belt-start.bin} "$out/"
elif [[ ${2:-} == -TRPForearmLayer ]]; then
    out=$(trp_result_directory "$PWD/Artifacts/GarmentArchitecture" Anny_A_Forearm_Regional_T2)
    cp "${3#-TRPForearmData=}" "$out/forearm.bin"
elif [[ ${2:-} == -TRPRigidCylinder && ${3:-} == -TRPT1Feedback ]]; then
    out=$(trp_result_directory "$PWD/Artifacts/GarmentArchitecture" R2_T1_Cuff_Feedback_and_Recovery)
elif [[ ${2:-} == -TRPRigidCylinder ]]; then
    out=$(trp_result_directory "$PWD/Artifacts/GarmentArchitecture" R1_Cuff_Kinematic_Cylinder_Contact_and_Radius)
else
    out=$(trp_result_directory "$PWD/Artifacts/TissuePhysics" Chaos_Impact_Cylinder_and_Vertex_Springs)
fi
echo "$out"
model=$(realpath "${1:?path to Anny.trp}")
sha256sum "$model" Binaries/Linux/libUnrealEditor-TRP.so > "$out/inputs.sha256"
timeout --kill-after=15s 240 "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" \
    -game -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog -stdout -FullStdOutLogOutput -NoLogTimes \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" \
    -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache" \
    "-TRPFit=$model" "-TRPWhole=$out" -TRPTissueBench "${@:2}" >"$out/run.log" 2>&1
grep -q TRP_WHOLE_COMPLETE "$out/run.log"
grep -q 'LogExit: Exiting.' "$out/run.log"
if grep -m4 -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$out/run.log"; then exit 1; fi
(cd "$out"; sha256sum *.csv > SHA256SUMS)
