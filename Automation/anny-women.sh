#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/result-directory.sh
out=$(trp_result_directory "$PWD/Artifacts/AnnyWomen" "Anny_Age25_Female_Fit_Profiles_A_to_E")
echo "$out"
export OPENBLAS_NUM_THREADS=1
{
    .venv-anny/bin/python Automation/anny-women.py "$out"
    g++ -O3 -std=c++17 -shared -fPIC Automation/anny-studio.cpp -o "$out/studio.so"
    .venv-anny/bin/python Automation/anny-sheets.py "$out"
    (
        cd "$out"
        python3 -m zipfile -c Anny-25-variants.zip front.png side.png back.png {A,B,C,D,E}.png profiles.json measurements.csv
        python3 -m zipfile -t Anny-25-variants.zip
        sha256sum *.npz *.png *.json *.zip measurements.csv >SHA256SUMS
        sha256sum --quiet -c SHA256SUMS
    )
} > "$out/generation.log" 2>&1
printf '%s\n' "$out" >Artifacts/AnnyWomen/latest.txt
