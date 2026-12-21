#!/usr/bin/env bash
# Once per profile. The MakeHuman and the original SF7 calibrations serve different purposes.
set -euo pipefail
cd "$(dirname "$0")/../../.."
lab=$PWD/Experiments/VisualWardrobe
base=$PWD/Artifacts/BakedWardrobe
a=$PWD/Experiments/BakedWardrobe/SideFX/AdaptiveCore
py=$PWD/.venv-anny/bin/python
export P0="$(realpath -e "$1")/body" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=4
export PYTHONPATH="$base/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs"
ref=$PWD/Artifacts/VisualWardrobe/2026-12-20_10-03-26Z_V01_3_Anny_B_S_T_Adaptive_Reserve
known=$PWD/Artifacts/makehuman104
if [[ ! -f $P0/audit.so ]]; then
    g++ -O3 -std=c++17 -shared -fopenmp -fPIC -IAutomation -IExperiments/GarmentRelease -I"$a" "$a/audit.cpp" -o "$P0/audit.so"
    cp "$known/body/stencil.npz" "$P0"
fi
PYTHONPATH="$PWD/Experiments/BakedWardrobe:$PYTHONPATH" "$py" - "$P0/$2" <<'PY'
from pathlib import Path
import sys
import numpy as np
from motions import CLIPS, matrices, check
folder = Path(sys.argv[1])
top, body = [dict(np.load(folder/(name+'.npz'))) for name in ('topology','neutral')]
for name in CLIPS:
    t, u, peak, m = matrices(name, top, body)
    check(name, top, body, peak, m)
    np.savez_compressed(folder/(name+'.npz'), seconds=t, envelope=u, peak=peak, transform_cm=m)
PY
export SF70=$known/coarse
"$lab/ProfileTransfer/shells.sh" "$P0" "$a" "$py" "$2"
grep -q ' ok ' "$P0/$2/shell.status"
export SF70=$base/2026-12-17_16-43-38Z_SF7_0_Anny_S_Full_Body_Inner_Surface
cd "$P0"
PYTHONPATH="$lab/Reserve:$PYTHONPATH" "$py" - "$known/body" "$ref" "$2" <<'PY'
import json, sys
from pathlib import Path
import numpy as np
from prepare_maps import build
src, ref = map(Path, sys.argv[1:3])
cal = dict(height_cm=json.loads((src/'S/profile.json').read_text())['height_cm'],
           gap_mm=np.load(ref/'S/controls.npz')['gap_mm'])
build(Path.cwd(), Path.cwd(), [sys.argv[3]], cal)
PY
cp -r summary "$2/"
