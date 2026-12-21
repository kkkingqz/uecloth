#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$(realpath -e "$1")
{
    # Include the source files of the existing probes, but take data from the two actual runs.
    cut -c67- Docs/Reports/VisualWardrobe/V09/V09_6_7/inputs.sha256 | grep -E '^(Source|Experiments)/|V04_1_L_Pattern_Resources_and_Anny_Stand/primary/|14-20-23Z_.*/inspect|/geometry\.so$'
    printf '%s\n' "$trial"/*.{sh,cpp,py} "$lab"/MakeHuman/{outfits,check_wardrobe}.py \
        "$lab"/MotionHistory/prepare.py "$archive/quality.csv" \
        Artifacts/makehuman104/{pack,gait/parts}/{clips.txt,profiles.txt} \
        "$lab"/TissueLab/layout.py
    for profile in B S T; do
        printf '%s\n' "$archive/$profile"/fit/package/* \
            "$archive/$profile"/live/{joined.npy,W09_W21_fast0/{source.bin,skin.npy,guide.npy,shown.npy,geometry.csv}} \
            Artifacts/wardrobe104/"$profile"/fit/package/* \
            Artifacts/makehuman104/{pack,gait/parts}/"$profile".bin \
            Artifacts/makehuman104/gait/parts/"$profile".rig.npz Artifacts/makehuman104/idle/Idle_"$profile".bin
    done
} | LC_ALL=C sort -u | xargs sha256sum >"$out/inputs.sha256"
(cd "$out" && find . -type f ! -name 'inputs.sha256' ! -name 'outputs.sha256' -print0 |
    xargs -0 -P 2 -n 1 sha256sum | LC_ALL=C sort -k2 >outputs.sha256)
