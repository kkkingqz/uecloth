#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$(realpath -e "$1")
prior=Docs/Reports/VisualWardrobe/V09/V09_6_5
{
    cut -c67- "$prior/inputs.sha256"
    python3 -c 'import sys,json; print(*json.load(open(sys.argv[1])),sep="\n")' "$out/prepared/sources.json"
    printf '%s\n' "$cost"/*.{py,cpp,sh} "$dressing"/*.{py,sh} "$cross"/*.py "$route"/*.py \
        "$lab/ClothSurface/"{cloth_filter,lite,finish}.py "$strap"/{guard,check,load_case}.py \
        "$root"/2026-12-20_15-01-35Z_V04_1_L_Pattern_Resources_and_Anny_Stand/primary/W44/pattern.{json,npz} \
        "$root"/2026-12-21_09-45-37Z_V09_6_5_Anny_B_L_W21_Straps_and_Hem/standard/W09_W21_joined/source.bin
} | LC_ALL=C sort -u | xargs sha256sum >"$out/inputs.sha256"
(cd "$out" && find . -type f ! -name 'inputs.sha256' ! -name 'outputs.sha256' -print0 |
    xargs -0 -P 4 -n 1 sha256sum | LC_ALL=C sort -k2 >outputs.sha256)
