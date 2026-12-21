#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
lab=Experiments/VisualWardrobe
here=$lab/WaistSupport
br=$lab/BeltRetention
root=Artifacts/VisualWardrobe
prior=$root/2026-12-20_16-19-01Z_V05_Anny_L_Sliding_Belt_Support_and_Long_Motion
matrix=Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments
py=.venv-anny/bin/python
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=1
export PYTHONPATH="$PWD/$br:$PWD/$matrix/S/libs"
controls=(WebbingMotion_B_665 RibMotion_B_665 Formed_B_665 Archive_{B,S,T}_W44_{0,1})
inputs() {
    sha256sum "$here"/*.{py,sh,txt} "$br"/{simulate_belt.py,measure.py,contact.cpp,editor.sh,export.py,setup_case.py} \
        "$lab"/{FitCapacity/inputs,FitCapacity/envelope,MovingContact/slide,Coverage/bands,StaticCompression/series,PatternResource/fit_inputs,GarmentTransfer/transfer}.py \
        "$root"/2026-12-20_15-44-47Z_V04_3*/geometry.so \
        "$root"/2026-12-20_14-20-23Z_V03_4*/inspect.so \
        "$root"/2026-12-20_10-03-26Z_V01_3*/{B,S,T}/{Reserve,controls}.npz \
        "$root"/2026-12-20_11-14-09Z_V02_1*/{B,S,T}/rig.npz \
        "$root"/2026-12-20_11-44-14Z_V02_2*/{B,S,T}/basis.npz \
        "$root"/2026-12-20_15-01-35Z_V04_1*/primary/{W44,W49}/pattern.npz \
        "$matrix"/{B,S,T}/rig.npz "$matrix"/B/launcher-16/hython-trp \
        Docs/Reports/VisualWardrobe/V05/Retention/{inputs,results,states}.sha256 \
        Experiments/BakedWardrobe/{UEPlayback/Matrix/sections.py,SideFX/PatternShowcase/coupled.py} \
        Experiments/BakedWardrobe/UEPlayback/editor.sh Source/TRP/Private/FittingRoom/{WaistCheck,SurfacePlayback}.cpp
    for id in "${controls[@]}"; do
        sha256sum "$prior/$id"/{case.json,meta.npz,W*.npz,motion/clips.json} "$prior/data/$id".{csv,npz}
    done
    sha256sum "$prior"/Archive_{B,S,T}_W44_{0,1}/motion/{targets.npz,W44/body.npy,W44/cloth.npy}
    sha256sum "$prior"/{WebbingMotion_B_665,RibMotion_B_665,Formed_B_665}/motion/{targets.npz,W49/trajectory.npz}
}
finish() {
    "$py" "$here/review.py" "$1"
    "$py" "$here/verify.py" "$1" "$prior"
    "$py" "$here/guides.py" "$1"
    "$py" "$br/export.py" "$1/data" "$1/ue" >"$1/export.log"
    "$br/editor.sh" "$1/ue" >"$1/editor.log" 2>&1
    grep -Ff "$1/export.log" "$1/editor.log"
}
outputs() {
    (cd "$1"
     sha256sum base inputs.sha256 room/*/{wardrobe.txt,*/clips.txt,*/sf7.bin} readback/*/*.bin depth_?.npz waist_*.npz *.csv cuts/*.csv local/*.csv data/*.{npz,csv} ue/*.wb5 \
         {Woven*,Loops*}/case.json {Woven*,Loops*}/motion/W49/{audit.json,trajectory.npz,exit.json} \
         */motion/W49/supported.npy >outputs.sha256
     sha256sum --quiet -c outputs.sha256)
}
case ${1:-run} in
    inputs) inputs; exit ;;
    finish) finish "$2"; exit ;;
    outputs) outputs "$2"; exit ;;
    run) ;;
    *) exit 2 ;;
esac
out=$(realpath "$(trp_result_directory "$root" V09_2_Anny_B_W49_and_W44_B_S_T_Waist_Support)")
echo "$out"
git rev-parse HEAD >"$out/base"
inputs >"$out/inputs.sha256"
mkdir "$out"/{cuts,data,local}
"$br/compile.sh" "$out" >"$out/compile.log" 2>&1
"$py" "$here/depth.py" "$out" >"$out/depth.log"
for name in "${controls[@]}"; do
    ln -s "$PWD/$prior/$name" "$out/"
    ln -s "$PWD/$prior/data/$name".{csv,npz} "$out/data/"
done
"$py" "$here/cuts.py" "$out" "${controls[@]}" >"$out/old-cuts.log"
"$py" "$here/high.py" "$out" >"$out/high.log" 2>&1
"$here/series.sh" "$out" "$prior"
"$here/measure.sh" "$out" >"$out/measure.log" 2>&1
OMP_NUM_THREADS=1 "$py" "$here/strict.py" "$out" WebbingMotion_B_665 RibMotion_B_665 WovenLength WovenDepth WovenBoth LoopsBoth >"$out/local.log"
for kind in tape belt; do
    "$py" "$here/playback.py" "$out" "$kind" >"$out/$kind.log" 2>&1
done
finish "$out"
outputs "$out"
