#!/usr/bin/env bash
# Extend the validated cuts with material caps and the moving band experiment.
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/result-directory.sh
base=$(realpath "${1:?shirt-demo-data.sh output}")
cuff=$(realpath "${2:?regional moving bands trial}")
grid=$(cat "$base/grid.txt")
out=$(trp_result_directory "$PWD/Artifacts/GarmentIntegration" Anny_A_to_E_Shirts_Bands_and_Tissue_Maps)
echo "$out"
exec >"$out/prepare.log" 2>&1
for path in "$base/Shirts" "$cuff" "$grid"; do (cd "$path"; sha256sum --quiet -c SHA256SUMS); done
mkdir "$out/Shirts"
dest=$out/Shirts
(cd "$base/Shirts"; cut -c67- SHA256SUMS | xargs cp --parents -t "$dest")
for width in 94 100 108 116; do
    for fabric in stretch cotton woven; do
        for body in A B C D E; do
            src=$grid/$body/width-$width
            if [[ -f "$src/$fabric/fit.bin" ]]; then
                cmp "$src/rest2d.bin" "$dest/width-$width.bin"
                cp "$src/rest2d.bin" "$dest/$fabric-width-$width.bin"
                cp "$src/$fabric/fit.bin" "$dest/$body/fit-$fabric-width-$width.bin"
            fi
        done
    done
done
mkdir "$dest/Bands"
cp "$cuff"/{rig.bin,whole.bin,display.bin,regions.bin,regions.txt} "$dest/Bands"
.venv-anny/bin/python Automation/fit-model.py "$(cat "$cuff/input.txt")" "$dest/Bands/Anny.trp" "$cuff/Anny.zones" "$dest/Bands/links.bin"
printf '%s\n' "$base" "$cuff" > "$out/source.txt"
(cd "$dest"; test "$(find ? -name 'fit-*.bin' |wc -l)" -eq 36; sha256sum *.bin ?/* Bands/* > SHA256SUMS)
