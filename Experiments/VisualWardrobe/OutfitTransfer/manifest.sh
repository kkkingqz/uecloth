#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$(realpath -e "$1")
prior=Docs/Reports/VisualWardrobe/V09/V09_6_6
{
    cut -c67- "$prior/inputs.sha256" | grep -v '/standard/W09_W21_joined/source.bin$'
    for body in B S T; do
        recipe=$out/$body
        if [[ -d $out/regen/$body ]]; then recipe=$out/regen/$body; fi
        python3 -c 'import sys,json; print(*json.load(open(sys.argv[1])),sep="\n")' "$recipe/fit/sources.json"
        awk -F, -v root="$root" 'NR>1 {print root "/" $1}' "$out/$body/live/tracks.csv"
    done
    printf '%s\n' "$cost"/*.{py,cpp,sh} "$transfer"/*.{py,sh} "$dressing"/*.{py,sh} \
        "$lab/FitCapacity/"{inputs,static_fit}.py "$cache"/* "$strap"/{compile.sh,*.cpp}
} | LC_ALL=C sort -u | xargs sha256sum >"$out/inputs.sha256"
(cd "$out" && find . -type f ! -name 'inputs.sha256' ! -name 'outputs.sha256' -print0 |
    xargs -0 -P 4 -n 1 sha256sum | LC_ALL=C sort -k2 >outputs.sha256)
