#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
dest=$(realpath "${1:?output folder}")/restart
mkdir "$dest"
exec >"$dest/run.log" 2>&1
base=$PWD/Experiments/BakedWardrobe
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
export PYTHONPATH=$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs
.venv-anny/bin/python "$here/restart.py" "$dest"
for pair in S/W44 T/W09 B/W44; do
    b=${pair%/*}
    (
        if [[ $b == S ]]; then
            source "$base/SideFX/PatternShowcase/environment.sh"
        else
            source "$base/UEPlayback/Matrix/env.sh" "$b"
        fi
        cd "$dest/$b/motion"
        date -u
        python3 -u "$base/SideFX/PatternShowcase/launch.py" "${pair#*/}" --threads 16
    )
done
echo complete
