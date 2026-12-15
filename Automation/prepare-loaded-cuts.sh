#!/usr/bin/env bash
# Use the archived geometry and fits from garment-ease.py without regrading.
set -euo pipefail
cd "$(dirname "$0")/.."
out=$(realpath "${1:?result directory}")
prior=$(realpath "${2:?garment-ease.py results}")
grid=$(realpath Artifacts/FittedShirt/2026-12-14_18-22-30Z_*)
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
for kind in girth shape; do
    p=$out/$kind-cuts
    mkdir "$p"
    cp -a "$prior/ease/$kind/." "$p/"
    awk -F, -v kind="$kind" '$1==kind && $6=="ready" {sub("width-","",$3);print $2,$3,$4}' "$prior/ease.csv" >"$p/ready.txt"
    for b in A B E;do
        cut=$p/$b/width-100
        material=length10
        if [[ $b == E ]]; then material=sport;fi
        dest=$cut/$material
        mkdir "$dest"
        cp "$cut"/{input.txt,pattern.json,whole.bin,shirt.bin,shirt.npz,fabrics.json} "$dest/"
        if [[ $material == length10 ]]; then cp Experiments/GarmentSliding/fabrics.json "$dest/"; fi
        .venv-anny/bin/python Automation/shirt-fit.py "$dest" "$material" "$grid" >"$dest/run.log" 2>&1
        if [[ -s $dest/fit.bin ]];then echo "$b 100 $material" >>"$p/ready.txt";fi
    done
    while read -r b w m; do
        test -s "$p/$b/width-$w/$m/fit.bin"
        for item in rest2d.bin seams.json pattern.json shirt.bin;do cmp "$p/A/width-$w/$item" "$p/$b/width-$w/$item";done
    done <"$p/ready.txt"
    (cd "$p"; sha256sum ?/width-*/{*.bin,*.json,*.npz} ?/width-*/*/fit.* ready.txt >SHA256SUMS)
done
