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
old=${SF64:-"$base/2026-12-17_15-46-59Z_SF6_4_Tee_A01_Arms_Up_Pressure_Anny_S_B"}
d="$PWD/Experiments/BakedWardrobe/SideFX"
a="$d/ShoulderChest"
py="$PWD/.venv-anny/bin/python"
unset PYTHONPATH DISPLAY WAYLAND_DISPLAY HFS SHFS PYTHONOPTIMIZE HOUDINI_OCL_VENDOR
export TMPDIR="$HOME/.cache/sidefx/tmp" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
mkdir -p "$TMPDIR"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR"
analysis="$PWD/Experiments/BakedWardrobe/Slide:$PWD/Experiments/BakedWardrobe/Tee"
cache=
if [[ $# == 2 && $1 == --verify ]]; then
    cache=$(realpath -e "$2")
elif [[ $# != 0 ]]; then
    echo "usage: $0 [--verify INPUT_DIR]" >&2
    exit 2
fi
out=$(trp_result_directory "$base" SF6_5_Anny_S_Shoulder_Chest_Transfer)
echo "$out"
(cd "$old" && sha256sum -c --quiet SHA256SUMS)
sha256sum "$p0"/S/{topology,neutral,arms_up}.npz "$p3/S/input.npz" "$p0/patterns/G1.npz" \
    "$p1"/soft/S/{stand,bend}_fixed.npz "$p1"/local42/S/binding.npz "$p1/soft/shared_rest_m.npy" \
    "$old"/S_{bare,grip,slick}/{trajectory.npz,frames.csv} >"$out/inputs.sha256"
"$d/VellumTee/prepare.sh" "$out" >"$out/compile.log" 2>&1
g++ -std=c++17 -O3 -shared -fPIC -IAutomation -IExperiments/GarmentRelease \
    "$d/ChestResponse/skin.cpp" -o "$out/skin.so" >>"$out/compile.log" 2>&1
cd "$out"
if [[ -z $cache ]]; then
    cmp "$d/hython-trp" "$HOME/bin/sidefx/hython-trp"
    mkdir icd
    echo libnvidia-opencl.so.1 >icd/nvidia.icd
    export OCL_ICD_VENDORS="$out/icd" HOUDINI_OCL_DEVICETYPE=GPU HOUDINI_OCL_DEVICENUMBER=0
    export HOUDINI_OCL_REPORT_BUILD_LOGS=1 HOUDINI_USE_HFS_OCL=0
fi
for name in drive upper; do
    mkdir -p "$name/input/S"
    cp ./*.so "$name/"
    (
        cd "$name"
        "$py" "$a/drive.py" "$p0" "$p3" "$PWD/input" "$name"
        # solve.py loads the nominal mask from the sibling S directory.
        ln -s "$p3/S" S
        ln -s input/S test
        modes=(bare grip)
        if [[ $name == drive ]]; then modes+=(slick); fi
        if [[ -z $cache ]]; then
            python3 "$a/batch.py" "$p0" "$PWD/test" "${modes[@]}" >batch.log 2>&1
        else
            "$py" - "$cache/$name/input/S/input.npz" <<'PY'
import sys,numpy as np
a,b=np.load(sys.argv[1]),np.load('input/S/input.npz')
assert a.files==b.files
for k in a.files:
    np.testing.assert_array_equal(a[k],b[k])
PY
            for mode in "${modes[@]}"; do
                mkdir "S_$mode"
                cp "$cache/$name/S_$mode"/{trajectory.npz,audit.json,telemetry.json,exit.json,shell.npz} "S_$mode/"
            done
        fi
    )
done
export PYTHONPATH="$analysis"
(cd drive && bash "$a/read.sh" "$py" "$p0" "$p1" >reader.log 2>&1) &
pid=$!
(cd upper && bash "$a/read.sh" "$py" "$p0" "$p1" >reader.log 2>&1)
wait "$pid"
"$py" "$a/compare.py" "$p0" "$p1" "$p3" "$old" original/{bare,grip,slick} upper/{bare,grip} drive/{bare,grip,slick} >compare.log 2>&1
"$py" "$a/nearby.py" "$p0" "$p1" "$p3" "$old" original/{grip,slick} upper/grip drive/{grip,slick}
sha256sum ./*.csv */*.csv */input/S/input.npz */S_*/{frames.csv,trajectory.npz,audit.json,shell.npz,exit.json,telemetry.json} >SHA256SUMS
sha256sum -c --quiet SHA256SUMS
if [[ ${SF65_PREVIEW:-1} == 1 ]]; then
    unset PYTHONPATH SHFS OCL_ICD_VENDORS
    b=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
    cd drive
    "$b" -b -t 16 --factory-startup --python-exit-code 1 -P "$d/TeeLift/blender.py" -- "$PWD/input" grip detail \
        --check --compare-s "$old" "$p3" >grip-detail.log 2>&1
    sha256sum grip-detail.mp4 >MOVIES.sha256
fi
