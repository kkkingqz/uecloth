#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$(realpath -e "$1")
prior=Docs/Reports/VisualWardrobe/V09/V09_6_3
{
    cut -c67- "$prior/inputs.sha256"
    printf '%s\n' "$front"/*.{py,sh} "$cross/prepare_motion.py" "$lab/FramePipeline/pipeline.py" \
        "$lab/ClothSurface/"{cloth_filter,evaluate}.py "$lab/LengthTransfer/axial_markers.py" \
        "$ax"/tracks/W44_B_squat/{skin,guide,matrices}.npy \
        "$root"/2026-12-20_11-14-09Z_V02_1_Bare_B_S_T_Gravity_and_Inertia/B/rig.npz \
        "$root"/2026-12-20_15-01-35Z_V04_1_L_Pattern_Resources_and_Anny_Stand/primary/W44/pattern.{json,npz}
    for job in "$session"/*_reenter/session/{6/closed,7/SB}; do
        printf '%s\n' "$job"/rows.json "$job"/main/{directions.npz,W44_B_*.solver,W44_B_*.npy,W44_B_*.bin} \
            "$job"/room/W44_B_*/{support.bin,sf7.bin,clips.txt}
    done
    printf '%s\n' "$session"/*_reenter/session/6/cover/W44_B/*.npy
    for d in "$single"/{W44,W09_W44}_squat "$continuous"/W09_W44_joined; do
        printf '%s\n' "$d"/{skin,guide,mixed,shown}.npy "$(dirname "$d")/main/$(basename "$d").solver"
    done
} | LC_ALL=C sort -u | xargs sha256sum >"$out/inputs.sha256"
(cd "$out" && find . -type f ! -name 'inputs.sha256' ! -name 'outputs.sha256' -print0 |
    LC_ALL=C sort -z | xargs -0 sha256sum >outputs.sha256)
