#!/usr/bin/env bash
# Repeat the numerical experiment from the TRP project root. One CUDA job at a time.
set -euo pipefail
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
p=$(realpath "${1:?P0 directory}")
a=$(realpath "${2:?P1 directory}")
z=$(realpath "${3:?P1.2 directory}")
P=$(realpath "${4:?PPF CUDA tools from 01.8.3}")
v=$(trp_result_directory "$PWD/Artifacts/BakedWardrobe" P1_3_ZOZO_PPF_Tee_A01_B_S_T)
echo "$v"
exec >"$v/run.log" 2>&1
trap 'echo "Failure on line $LINENO" >&2' ERR
printf '%s\n' "$p" "$a" "$z" "$P" > "$v/source.txt"
r=Experiments/BakedWardrobe/PPFTee
w=Experiments/BakedWardrobe/Slide
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export PYTHONPATH="$PWD/$w:$PWD/Experiments/BakedWardrobe/Tee"
py=.venv-anny/bin/python
(cd "$p" && sha256sum --quiet -c inputs.sha256)
sha256sum "$P/driver/target/release/ppf-contact-solver" "$P/native/bin/libppfbe_cuda.so" "$a/soft/shared_rest_m.npy" "$p/patterns/G1.npz" > "$v/inputs.sha256"
grep -q '^96a1fb5ff467391fa8d3a5f516b830c6a1a79701cf582ba347c7dd08d171e42e ' "$v/inputs.sha256"
nvidia-smi --query-gpu=name,driver_version,utilization.gpu,memory.used --format=csv >"$v/gpu.csv"
"$w/build.sh" "$v"
g++ -std=c++17 -O3 -shared -fPIC -IAutomation -IExperiments/GarmentRelease "$r/check.cpp" -o "$v/check.so"
for k in B S T; do
    "$py" "$r/initial.py" "$p" "$a" "$v" "$k"
    for init in direct relaxed; do
        "$py" "$r/direct.py" "$p" "$a" "$v" "$k" "$init"
    done
done
for mode in direct relaxed limit fine open slide stiff; do
    for k in B S T; do
        export MAX_SECONDS=420
        if [[ $mode == slide || $mode == stiff ]]; then
            [[ $k == S ]] || continue
            export MAX_SECONDS=180
        fi
        if ! "$r/solve.sh" "$P" "$v" "$k" "$mode"; then
            grep -q 'element pairs too close' "$v/$mode/$k/export.log" || exit 1
            continue
        fi
        "$r/check.sh" "$p" "$a" "$v" "$k" "$mode"
    done
done
"$py" "$r/report.py" "$p" "$a" "$z" "$v"
"$r/compact.sh" "$v"
