#!/usr/bin/env bash
# V09.3, local editor only. Each run owns its outputs and its Unix socket.
set -euo pipefail
source "$(dirname "$0")/env.sh"
prior=$root/2026-12-21_06-09-47Z_V09_2_Anny_B_W49_and_W44_B_S_T_Waist_Support
patterns=$root/2026-12-20_15-01-35Z_V04_1_L_Pattern_Resources_and_Anny_Stand/primary
rigs=$root/2026-12-20_11-14-09Z_V02_1_Bare_B_S_T_Gravity_and_Inertia
inputs() {
    sha256sum "$here"/*.{py,cpp,sh} "$lab/FramePipeline/pipeline.py" "$tools/editor.sh" \
        Source/TRP/Private/FittingRoom/{FrameStudyBridge.h,FreeClothStudy.cpp,SurfacePlayback.cpp} \
        Experiments/{GarmentRelease/contacts.cpp,BakedWardrobe/SideFX/AdaptiveCore/audit.cpp} \
        "$lab"/{CloseFit/model,CloseFit/fit_surface,CloseFit/offsets,FrictionPressure/pressure,SkirtContact/device,SkirtContact/kernels,ClothSurface/lite,LengthTransfer/tracks,LengthTransfer/axial_room,FreeCloth/assets}.py \
        Docs/Reports/VisualWardrobe/V09/V09_1/inputs.sha256 "$prior"/{inputs,outputs}.sha256 \
        "$prior"/{RibMotion_B_665,LoopsBoth}/{W49.npz,motion/targets.npz,motion/W49/trajectory.npz} \
        "$prior"/data/{RibMotion_B_665,LoopsBoth}.csv "$patterns"/{W09,W21,W44}/pattern.npz \
        "$rigs"/{S,B,T}/{rig,Reserve}.npz "$fit"/fit/W09_{S,B,T}_{none,press}.npz \
        "$ax"/fit/{W44,W21}_{S,B,T}_{none,press}.npz \
        "$ax"/tracks/{W44_{S,B,T}_squat,W21_{S,B,T}_bend}/{skin,guide,matrices,slide}.npy \
        "$ax"/batch/input/W{21,44}_{S,B,T}_base/all.body \
        "$h"/room/W{21,44}_{S,B}_band/{sf7.bin,support.bin,fabric.txt} \
        "$c5"/room/W{21,44}_T_band/{sf7.bin,support.bin,fabric.txt} "$c5"/W21_{S,B,T}_offset.npy
}
outputs() {
    (cd "$1"
     sha256sum base inputs.sha256 *.csv *_top.npy prepared/*/*.{npy,csv} cover/*/*.npy \
       {SB,T,closed}/{checks/*.csv,main/plan.txt,main/*.{csv,solver,npy,bin},worker.csv} \
       {SB,T,closed}/room/*/{sf7.bin,support.bin,clips.txt,fabric.txt} \
       {SB,T}/main/input/*/{full.mesh,all.body} >outputs.sha256
     sha256sum --quiet -c outputs.sha256)
}
audit() {
    for group in SB T closed; do
        "$py" "$here/inspect_outfit.py" "$1/$group" "$ax" >"$1/$group/verified.log" 2>&1
    done
    "$py" "$here/report.py" "$1"
}
case ${1:-run} in
    inputs) inputs; exit ;;
    outputs) outputs "$2"; exit ;;
    audit) audit "$2"; exit ;;
    run) ;;
    *) exit 2 ;;
esac
out=$(realpath "$(trp_result_directory "$root" V09_3_Anny_S_B_T_Chaos_Outfit_Contact)")
echo "$out"
git rev-parse HEAD >"$out/base"
inputs >"$out/inputs.sha256"
sha256sum --quiet -c "$out/inputs.sha256"
"$here/compile.sh" "$out" >"$out/compile.log" 2>&1
"$py" "$here/prepare.py" "$out" "$ax" >"$out/prepare.log" 2>&1
"$here/launch.sh" "$out"
"$py" "$here/cover.py" "$out" "$ax" >"$out/cover.log" 2>&1
"$py" "$here/cover_room.py" "$out" "$ax"
"$here/editor.sh" "$out/closed" "$ax" "$h" "$c5" >"$out/closed/editor.log" 2>&1
"$py" "$here/failure.py" "$out" "$prior" >"$out/failure.log" 2>&1
audit "$out"
outputs "$out"
