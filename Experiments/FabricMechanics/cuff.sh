#!/usr/bin/env bash
set -euo pipefail
ulimit -c 0
cd "$(dirname "$0")/../.."
source Automation/ue-env.sh
source Automation/result-directory.sh
d=Experiments/FabricMechanics
py=.venv-newton/bin/python
dist=$(realpath "${1:?01.8.3 native distribution}")
driver=$(realpath "${2:?01.8.3 instrumented driver}")
t=$(trp_result_directory "$PWD/Artifacts/FabricMechanics" Fabric01_9_Cuff_Clearance_Grip_Sliding_Chaos_PPF)
echo "$t"
git rev-parse HEAD >"$t/head"
printf '%s\n' "$dist" "$driver" >"$t/input.txt"
sha256sum "$d"/{cuff*,ppf*,samples.py,cloth_exchange.py,solver_audit.py} \
    Source/TRP/Private/{FabricMechanics.cpp,FabricSubstep.inl} Automation/triangle-pairs.h \
    "$driver" "$dist/bin/libppfbe_cuda.so" >"$t/sources.sha256"
nvidia-smi --query-gpu=name,driver_version --format=csv >"$t/gpu.csv"
"$py" "$d/cuff_cases.py" "$t" >"$t/input.log" 2>&1
CARGO_TARGET_DIR="$dist/target/cuda" "$dist/ppf-contact-solver" python \
    "$PWD/$d/ppf_export.py" "$t/cases" "trp_019_$(date -u +%s)_$$" >"$t/export.log" 2>&1
"$py" -u "$d/cuff_cases.py" "$t" "$driver" >"$t/ppf.log" 2>&1 &
ppf_pid=$!
log="$t/editor.log"
timeout -k 15s 900s "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" \
    -game "-TRPFabricMechanics=$t/chaos" -TRPFabricCuff -TRPFabricAudit \
    -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" \
    -stdout -FullStdOutLogOutput -NoLogTimes -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache" \
    >"$log" 2>&1
grep -Fq 'TRP_FABRIC_COMPLETE' "$log"
grep -Fq 'LogExit: Exiting.' "$log"
if grep -m 1 -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$log"; then exit 1; fi
wait "$ppf_pid"
"$py" -u "$d/cuff_cases.py" "$t" "$driver" retry >"$t/retry.log" 2>&1
g++ -O3 -std=c++17 -Wall -Wextra -fopenmp -shared -fPIC -IAutomation "$d/cuff_distance.cpp" -o "$t/distance.so"
g++ -O3 -std=c++17 -Wall -Wextra -shared -fPIC "$d/ppf_gap.cpp" -o "$t/gap.so"
export OMP_NUM_THREADS=12
for mode in chaos ppf; do
    "$py" -u "$d/cuff_report.py" "$t" "$mode" >"$t/check-$mode.log" 2>&1
done
"$py" "$d/cuff_contact.py" "$t" >"$t/contact.log" 2>&1
"$py" "$d/cuff_plot.py" "$t/results"
(cd "$t/results" && sha256sum cuff-*.csv cuff.svg > checksums.txt && sha256sum -c checksums.txt)
