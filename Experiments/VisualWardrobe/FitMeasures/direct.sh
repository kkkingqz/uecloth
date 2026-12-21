#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
source Automation/result-directory.sh
root=$PWD/Artifacts/VisualWardrobe
matrix=$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments
profiles=$root/2026-12-20_10-29-11Z_V01_4_Anny_Profile_Transfer_Bounds
sf=$PWD/Experiments/BakedWardrobe/SideFX
out=${1:-$(trp_result_directory "$root" V04_3_Anny_Mid_Wide_Deep_L_Vellum_Stand)}
echo "$out"
exec >>"$out/direct.log" 2>&1
git rev-parse HEAD >"$out/base"
source "$sf/PatternShowcase/environment.sh"
for b in Mid Wide Deep; do
    target=$out/$b
    if [[ ! -f $target/ready ]]; then
        mkdir -p "$target/block0" "$target/slot"
        ln -sfn "$profiles/$b" "$target/slot/B"
        ln -sfn "$matrix/S/pairs.so" "$target/pairs.so"
        (cd "$target"; PYTHONPATH="$matrix/S/libs" "$py" "$here/prepare.py" "$profiles" "$matrix" "$target" "$b")
        touch "$target/ready"
    fi
done
for job in Mid/W30 Wide/W44 Deep/W44 Mid/W44 Mid/W09 Mid/W21 Mid/W49; do
    b=${job%/*}
    code=${job#*/}
    target=$out/$b
    if [[ ! -f $target/$code.npz ]]; then echo "No clean start $job"; continue; fi
    if [[ -s $target/block0/$code/trajectory.npz ]]; then echo "Recorded $job"; continue; fi
    echo "$(date -u +%FT%TZ) start $job"
    (cd "$target/block0"
     export SF70="$target" AC="$target/slot" P0="$target/slot"
     python3 -u "$sf/PatternShowcase/launch.py" "$code" --threads 16)
    echo "$(date -u +%FT%TZ) end $job"
done
echo complete
