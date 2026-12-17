#!/usr/bin/env bash
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
base="$PWD/Artifacts/BakedWardrobe"
p0=${P0:-"$base/2026-12-17_09-43-46Z_P0_Anny_B_S_T_60Hz"}
p1=${P1:-"$base/2026-12-17_09-48-50Z_P1_Tee_B_S_T_Blender_UE"}
p3=${P13:-"$base/2026-12-17_11-03-23Z_P1_3_ZOZO_PPF_Tee_A01_B_S_T"}
prior=${SF65:-"$base/2026-12-17_16-15-23Z_SF6_5_Anny_S_Shoulder_Chest_Transfer"}
src="$prior/drive"
d="$PWD/Experiments/BakedWardrobe/SideFX"
z="$d/TeeStrain"
w="$d/TeeLift"
py="$PWD/.venv-anny/bin/python"
unset PYTHONPATH DISPLAY WAYLAND_DISPLAY HFS SHFS PYTHONOPTIMIZE HOUDINI_OCL_VENDOR
export TMPDIR="$HOME/.cache/sidefx/tmp" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
mkdir -p "$TMPDIR"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR"
export PYTHONPATH="$PWD/Experiments/BakedWardrobe/Slide:$PWD/Experiments/BakedWardrobe/Tee"
cache=
if [[ $# == 2 && $1 == --verify ]]; then
    cache=$(realpath -e "$2")
elif [[ $# != 0 ]]; then
    echo "usage: $0 [--verify INPUT_DIR]" >&2
    exit 2
fi
out=$(trp_result_directory "$base" SF6_6_Anny_S_Tee_A01_Two_Percent)
echo "$out"
(cd "$prior" && sha256sum --quiet -c SHA256SUMS)
sha256sum "$p0"/S/{topology,neutral,arms_up}.npz "$p3/S/input.npz" "$p0/patterns/G1.npz" \
    "$p1"/soft/S/{stand,bend}_fixed.npz "$p1"/local42/S/binding.npz "$p1/soft/shared_rest_m.npy" \
    "$src"/input/S/input.npz "$src"/S_{bare,grip}/{trajectory.npz,frames.csv} >"$out/inputs.sha256"
"$d/VellumTee/prepare.sh" "$out" >"$out/compile.log" 2>&1
g++ -std=c++17 -O3 -shared -fPIC -IAutomation -IExperiments/GarmentRelease \
    "$d/ChestResponse/skin.cpp" -o "$out/skin.so" >>"$out/compile.log" 2>&1
cd "$out"
for name in rigid standing middle raised clean bend top fixed smooth mid_smooth high_smooth; do
    mkdir "$name"
    cp ./*.so "$name/"
    (
        cd "$name"
        phase=0
        flags=()
        case "$name" in
            middle|bend|mid_smooth) phase=42 ;;
            raised|top|high_smooth) phase=90 ;;
        esac
        case "$name" in
            rigid|fixed) flags+=(--fixed) ;;
        esac
        case "$name" in
            clean|bend|top) flags+=(--regular) ;;
            fixed|*smooth) flags+=(--smooth) ;;
        esac
        if [[ -n $cache ]]; then
            cp "$cache/$name"/{fit.csv,fit_9.npz} ./
        else
            "$py" "$z/fit.py" "$p0" "$p1" "$src/input" "$phase" "${flags[@]}" >fit.log 2>&1
        fi
    )
done
mkdir -p standard torso compressed/input/S
cp -r "$src/S_bare" standard/
ln -s "$src/input" standard/input
ln -s "$src/input" torso/input
(cd compressed && "$py" "$z/preload.py" "$src/input" ../smooth && ln -s "$p3/S" S && ln -s input/S test)
if [[ -z $cache ]]; then
    mkdir icd
    echo libnvidia-opencl.so.1 >icd/nvidia.icd
    export OCL_ICD_VENDORS="$out/icd" HOUDINI_OCL_DEVICETYPE=GPU HOUDINI_OCL_DEVICENUMBER=0
    export HOUDINI_OCL_REPORT_BUILD_LOGS=1 HOUDINI_USE_HFS_OCL=0
    (cd standard && env -u PYTHONPATH python3 "$z/batch.py" "$p0" "$src/test" 45 grip >batch.log 2>&1)
    (cd torso && env -u PYTHONPATH python3 "$z/batch.py" "$p0" "$src/test" 120 bare_torso grip_torso >batch.log 2>&1)
    (cd compressed && cp -r ../torso/S_bare_torso ./ && env -u PYTHONPATH python3 "$z/batch.py" "$p0" "$PWD/test" 120 grip_torso >batch.log 2>&1)
else
    for name in standard/S_grip {torso,compressed}/S_{bare,grip}_torso; do
        mkdir "$name"
        cp "$cache/$name"/{trajectory.npz,audit.json,shell.npz,telemetry.json,exit.json} "$name/"
    done
fi
read_case() (
    cp ./*.so "$1/"
    cd "$1"
    "$py" "$w/measure_lift.py" "$p0" "$p1" "$PWD/input" "S_bare$2" "S_grip$2" >analysis.log 2>&1
    "$py" "$w/summary.py" "S_bare$2" "S_grip$2"
    "$py" "$w/regions.py" "$p0" "$PWD/input" "S_grip$2"
)
read_case standard '' &
pid1=$!
read_case torso _torso &
pid2=$!
read_case compressed _torso
wait "$pid1"
wait "$pid2"
"$py" "$z/stats.py" "$p0" "$p1" "$src" original standard torso compressed
sha256sum ./*.csv */{fit_9.npz,fit.csv,two_percent.csv,summary.csv,regions.csv} */S_*/{frames.csv,trajectory.npz,audit.json,shell.npz,exit.json,telemetry.json} compressed/input/S/input.npz >SHA256SUMS
sha256sum --quiet -c SHA256SUMS
if [[ ${SF66_PREVIEW:-1} == 1 ]]; then
    unset PYTHONPATH SHFS OCL_ICD_VENDORS
    b=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
    render_pair() {
        "$b" -b -t 16 --factory-startup --python-exit-code 1 -P "$w/blender.py" -- "$out/compressed/input" \
            grip_torso detail --compare-s "$src" "$src/input" --check "$@" >grip_torso-detail.log 2>&1
    }
    mkdir static
    (cd static && render_pair --static --stills)
    (cd compressed && render_pair)
fi
