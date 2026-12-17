#!/usr/bin/env bash
# Main P1 series, excluding the discarded fast setup and the optional incremental guide.
set -euo pipefail
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
p=$(realpath "${1:?Pass a completed P0 folder}")
out=$(trp_result_directory "$PWD/Artifacts/BakedWardrobe" P1_Tee_B_S_T_Blender_UE)
echo "$out"
exec >"$out/run.log" 2>&1
trap 'echo "Failure on line $LINENO" >&2' ERR
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 TRP_ARM_ROWS=49
export BLENDER=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
t=Experiments/BakedWardrobe/Tee
py=.venv-anny/bin/python
soft=$out/soft
mkdir -p "$soft"/{B,S,T}
(cd "$p" && sha256sum --quiet -c inputs.sha256)
cmp "$p/patterns/inventory.csv" Docs/Reports/BakedWardrobe/inventory.csv
printf '%s\n' "$p" >"$out/source.txt"
blender_step() {
    local file=$1
    shift
    "$BLENDER" -b -t 3 --factory-startup --python-exit-code 1 -P "$t/$file.py" -- "$p" "$@"
}
g++ -O3 -std=c++17 -shared -fPIC Automation/shirt-placement.cpp -o "$out/search.so"
g++ -O3 -std=c++17 -shared -fPIC -IAutomation -IExperiments/GarmentRelease "$t/measure.cpp" -o "$out/check.so"
"$t/finish.sh" "$soft"
"$py" "$t/rest.py" "$p" "$out"
blender_step start "$out"
cp "$out"/{search.so,shared_rest_m.npy} "$soft/"
for k in B S T; do cp "$out/$k"/{compressed,original}.npz "$soft/$k/"; done
for clip in stand bend half arms_up; do
    frames=160
    if [[ $clip == arms_up ]]; then frames=540; fi
    jobs=()
    for k in B S T; do
        "$t/drape.sh" "$p" "$soft" "$k" "$clip" compressed "$frames" &
        jobs+=("$!")
    done
    for pid in "${jobs[@]}"; do wait "$pid"; done
    blender_step freeze "$soft" "$clip"
    if [[ $clip == stand ]]; then blender_step keys "$soft"; fi
done
for key in direct42 direct90 local42; do
    blender_step pack "$soft" "$key" "$out/$key"
    "$t/editor.sh" "$out/$key"
    jobs=()
    for k in B S T; do
        "$py" "$t/audit.py" "$p" "$out" "$key" "$k" > "$out/$key/$k/audit.log" 2>&1 &
        jobs+=("$!")
    done
    for pid in "${jobs[@]}"; do wait "$pid"; done
done
for k in B S T; do "$py" "$t/local.py" "$p" "$out" "$k"; done
"$py" "$t/report.py" "$p" "$out"
"$t/archive.sh" "$out"
echo OK
