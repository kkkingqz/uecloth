#!/usr/bin/env bash
# Reproduce the V08.6 skirt GPU study. No packaging or remote provider.
set -euo pipefail
umask 077
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
lab=Experiments/VisualWardrobe
here=$lab/SkirtContact
h=Artifacts/VisualWardrobe/2026-12-20_19-32-18Z_V08_4_Anny_S_B_W21_W44_Moving_Boundary_Chaos
tools=$lab/LengthTransfer
root=Artifacts/VisualWardrobe
ax=$root/2026-12-20_18-33-22Z_V08_2_Anny_L_W21_W22_W44_Axial_Transfer_Chaos
libs=Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs
py=.venv-anny/bin/python
fit=$root/2026-12-20_15-58-47Z_V04_4_L_Anny_Capacity_Pressure_Release_and_Hold
export PYTHONPATH="$PWD/$lab/ClothSurface:$PWD/$lab/MovingBoundary:$PWD/$fit/libs:$PWD/$lab/FrictionPressure:$PWD/$tools:$PWD/$lab/CloseFit:$PWD/$libs"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 OMP_THREAD_LIMIT=1 RAYON_NUM_THREADS=1
c5=$root/2026-12-20_19-54-48Z_V08_5_Anny_S_B_T_Fit_and_Cloth_Motion
ref=Docs/Reports/VisualWardrobe/V08/V08_5
inputs() {
    sha256sum "$here"/*.{py,sh} "$ref"/{inputs.sha256,events.csv,area-summary.csv} \
        "$lab"/ClothSurface/{evaluate,area,tables,cloth_filter}.py \
        "$h"/{inputs.sha256,outputs.sha256} "$c5"/{inputs.sha256,outputs.sha256} \
        "$ax"/tracks/W44_{S,B,T}_squat/{guide,skin,matrices,slide}.npy \
        "$h"/room/W44_{S,B}_band/sf7.bin "$h"/second_room/W44_{S,B}_renew{normal,drop}/sf7.bin \
        "$h"/main/W44_{S,B}_band_{normal,drop}_{rest,move}.{bin,csv} \
        "$h"/second/W44_{S,B}_renew_{normal,drop}_{rest,move}.{bin,csv} \
        "$c5"/room/W44_T_band/sf7.bin "$c5"/main/W44_T_band_{normal,drop}_{rest,move}.{bin,csv}
}
outputs() {
    (cd "$1"
     sha256sum base {base,fast,detail,aligned}.csv stage/*/*.npy metrics/*.csv >outputs.sha256
     sha256sum --quiet -c outputs.sha256)
}
audit() {
    "$py" "$here/audit.py" "$1" "$c5" "$h" "$ax" fast aligned belt contact >"$1/audit.log" 2>&1
    "$py" "$here/skirt_results.py" "$1" "$ref" fast aligned belt contact
}
case ${1:-run} in
    inputs) inputs; exit ;;
    outputs) outputs "$2"; exit ;;
    audit) audit "$2"; exit ;;
    run) ;;
    *) exit 2 ;;
esac
out=$(realpath "$(trp_result_directory "$root" V08_6_Skirt_W44_Anny_S_B_T_GPU_Contact)")
echo "$out"
git rev-parse HEAD >"$out/base"
mkdir "$out"/{metrics,stage}
inputs >"$out/inputs.sha256"
sha256sum --quiet -c "$out/inputs.sha256"
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv >"$out/hardware.txt"
for trial in base fast detail aligned; do
    "$py" "$here/pilot.py" "$out" "$c5" "$h" "$ax" "$trial" >"$out/$trial.log" 2>&1
done
for tag in fast aligned belt contact; do
    "$py" "$here/series.py" "$out" "$c5" "$h" "$ax" "$tag" >"$out/$tag-series.log" 2>&1
done
"$py" "$here/repeat.py" "$out" "$c5" "$h" "$ax" >"$out/repeat.log" 2>&1
audit "$out"
outputs "$out"
