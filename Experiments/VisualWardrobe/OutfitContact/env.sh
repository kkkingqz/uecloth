#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "${BASH_SOURCE[0]}")/../../.."
source Automation/result-directory.sh
lab=Experiments/VisualWardrobe
here=$lab/OutfitContact
h=Artifacts/VisualWardrobe/2026-12-20_19-32-18Z_V08_4_Anny_S_B_W21_W44_Moving_Boundary_Chaos
tools=$lab/LengthTransfer
root=Artifacts/VisualWardrobe
ax=$root/2026-12-20_18-33-22Z_V08_2_Anny_L_W21_W22_W44_Axial_Transfer_Chaos
libs=Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs
py=.venv-anny/bin/python
fit=$root/2026-12-20_15-58-47Z_V04_4_L_Anny_Capacity_Pressure_Release_and_Hold
export PYTHONPATH="$PWD/$lab/SkirtContact:$PWD/$lab/ClothSurface:$PWD/$lab/MovingBoundary:$PWD/$fit/libs:$PWD/$lab/FrictionPressure:$PWD/$tools:$PWD/$lab/CloseFit:$PWD/$libs"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 OMP_THREAD_LIMIT=1 RAYON_NUM_THREADS=1
c5=$root/2026-12-20_19-54-48Z_V08_5_Anny_S_B_T_Fit_and_Cloth_Motion
export PYTHONPATH="$PWD/$lab/FramePipeline:$PYTHONPATH"
