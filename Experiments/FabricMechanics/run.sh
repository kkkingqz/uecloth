#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
source Automation/ue-env.sh
source Automation/result-directory.sh
case "${1:-}" in
    stock|projection|small|substep|grip|direction) ;;
    *) echo 'run.sh stock|projection|small|substep|grip|direction' >&2; exit 2;;
esac
out=$(trp_result_directory "$PWD/Artifacts/FabricMechanics" "Chaos_Strip240mm_Band300mm_$1")
echo "$out"
cp Experiments/FabricMechanics/README.md "$out/protocol.md"
cp Experiments/FabricMechanics/SubstepContact.md "$out/substep-plan.md"
git rev-parse HEAD >"$out/head"
sha256sum Experiments/FabricMechanics/{samples.py,run.sh} Source/TRP/{TRP.cpp,Private/FabricMechanics.cpp,Private/FabricSubstep.inl,Public/Garment/PatternCloth.h} >"$out/sources.sha256"
.venv-anny/bin/python Experiments/FabricMechanics/samples.py "$out" "$1" | tee "$out/analytic.log"
timeout -k 15s 600s "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" \
    -game "-TRPFabricMechanics=$out" -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" \
    -stdout -FullStdOutLogOutput -NoLogTimes -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache" \
    >"$out/editor.log" 2>&1
grep -Fq 'TRP_FABRIC_COMPLETE' "$out/editor.log"
grep -Fq 'LogExit: Exiting.' "$out/editor.log"
if grep -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$out/editor.log"; then exit 1; fi
(cd "$out" && shopt -s nullglob && sha256sum ./*.sample ./*.raw ./*.json ./*.stages >data.sha256)
