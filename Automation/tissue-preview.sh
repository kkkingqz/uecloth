#!/usr/bin/env bash
# Exercise the experimental controls locally, without an autonomous game build.
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/ue-env.sh
source Automation/result-directory.sh
root=$(realpath "${1:?combined-data.sh results}")/Shirts
out=$(trp_result_directory "$PWD/Artifacts/TissuePhysics" Anny_Backstop_Comparison_Controls)
echo "$out"
(cd "$root"; sha256sum --quiet -c SHA256SUMS)
timeout --kill-after=10s 300 "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" \
    -game -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog -stdout -FullStdOutLogOutput -NoLogTimes \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" \
    -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache" \
    "-TRPFit=$root/A/Anny.trp" "-TRPTune=$root/A" "-TRPPatterns=$root" \
    -TRPCombined -TRPShirt -TRPShirtBend=.95 -TRPShirtEdge=.78 -TRPThickness=.20 -TRPSubsteps=4 \
    -TRPShirtReference=44 -TRPShirtCarry=.12 -TRPShirtFriction=.5 -TRPShirtDamping=.025 \
    "-TRPFitPreview=$out" -TRPTissueCheck >"$out/run.log" 2>&1
grep 'TRP_TISSUE_VIEW' "$out/run.log"
grep -q 'TRP_TISSUE_VIEW index=4 mesh=0 stop=1 order=0 mass=0 reference=1 bands=0' "$out/run.log"
grep -q 'TRP_TISSUE_VIEW index=8 mesh=0 stop=1 order=1 mass=2 reference=0 bands=1 springs=1' "$out/run.log"
grep -q 'TRP_TISSUE_VIEW index=9 mesh=0 stop=1 order=1 mass=2 reference=0 bands=1 springs=2' "$out/run.log"
grep -q 'TRP_TISSUE_VIEW index=10 mesh=1 stop=0 order=1 mass=2 reference=0 bands=1 springs=0' "$out/run.log"
grep -q 'LogExit: Exiting.' "$out/run.log"
if grep -m4 -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$out/run.log"; then exit 1; fi
