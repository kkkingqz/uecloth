#!/usr/bin/env bash
set -euo pipefail
umask 077
ulimit -c 0
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
source Experiments/BakedWardrobe/SideFX/PatternShowcase/environment.sh
out=$(realpath -e "$1")
launcher="$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/B/launcher-16/hython-trp"
for b in S B T; do
    cd "$out/$b"
    export SF70="$PWD"
    for zone in chest.L abdomen glute.L; do
        if [[ -f "$zone/done" ]]; then continue; fi
        mkdir "$zone"
        echo "$b $zone $(date -u)"
        (cd "$zone"
         time "$launcher" "$here/vellum.py" "$zone" > solve.log 2>&1
         test -s trajectory.npz && test -s audit.json && touch done)
    done
done
