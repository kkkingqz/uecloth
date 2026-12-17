#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
source Automation/ue-env.sh
source Automation/result-directory.sh
d=Experiments/FabricMechanics
py=.venv-newton/bin/python
ppf=$(realpath "${1:?Pass the 01.8.3 directory containing cases/held and cases/free_300}")
out=$(trp_result_directory "$PWD/Artifacts/FabricMechanics" Fabric01_8_5_PPF_to_Chaos_Cuff_Restart)
echo "$out"
git rev-parse HEAD >"$out/head"
printf '%s\n' "$ppf" >"$out/input.txt"
(cd "$ppf" && grep -E '  [.]/cases/(held|free_300)/' SHA256SUMS | sha256sum --quiet -c -)
for phase in first control settled; do
    "$py" "$d/selection.py" "$ppf" "$out" "$phase" >"$out/$phase-input.log" 2>&1
    log="$out/$phase-editor.log"
    timeout -k 15s 480s "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" \
        -game "-TRPFabricMechanics=$out/$phase" -TRPFabricRestMetric -TRPFabricAudit \
        -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog \
        "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" \
        -stdout -FullStdOutLogOutput -NoLogTimes -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache" \
        >"$log" 2>&1
    grep -Fq 'TRP_FABRIC_COMPLETE' "$log"
    grep -Fq 'LogExit: Exiting.' "$log"
    if grep -m 1 -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$log"; then exit 1; fi
done
sha256sum "$d"/selection* "$d"/{samples,measure,rest_inputs,rest_metric,solver_audit,ppf_analysis,ppf_run,cloth_exchange,ppf_cases}.py \
    "$d/ppf_gap.cpp" Source/TRP/Private/{FabricMechanics.cpp,FabricSubstep.inl,FabricFold.inl,FabricSolverAudit.inl} \
    Source/TRP/Public/Garment/PatternCloth.h "$ppf/SHA256SUMS" >"$out/sources.sha256"
g++ -std=c++17 -O3 -fPIC -shared "$d/ppf_gap.cpp" -o "$out/gap.so" >"$out/compiler.log" 2>&1
"$py" -u "$d/selection_report.py" "$out" >"$out/analysis-final.log" 2>&1
"$py" "$d/selection_plot.py" "$out"
(cd "$out" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
