#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$(realpath -e "$1")
prior=Docs/Reports/VisualWardrobe/V09/V09_6_3
{
    cut -c67- "$prior/inputs.sha256"
    printf '%s\n' "$strap"/*.{py,cpp,sh} "$cross/prepare_motion.py" "$cross/shirt_check.py" \
        "$lab/ClothSurface/"{cloth_filter,lite,finish}.py \
        "$lab/FitMeasures/measures.py" "$lab/OutfitContact/catalog.py" \
        "$root"/2026-12-20_15-01-35Z_V04_1_L_Pattern_Resources_and_Anny_Stand/primary/W21/pattern.{json,npz} \
        Experiments/BakedWardrobe/SideFX/{AdaptiveCore/audit,BodyRig/clearance}.cpp
} | LC_ALL=C sort -u | xargs sha256sum >"$out/inputs.sha256"
(cd "$out" && find . -type f ! -name 'inputs.sha256' ! -name 'outputs.sha256' -print0 |
    xargs -0 -P 6 -n 1 sha256sum | LC_ALL=C sort -k2 >outputs.sha256)
