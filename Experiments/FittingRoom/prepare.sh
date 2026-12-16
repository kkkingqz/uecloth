#!/usr/bin/env bash
# Local inputs frozen for the December 16 experiments. Rebuild them in their own series if absent.
set -euo pipefail
cd "$(dirname "$0")/../.."
source Automation/result-directory.sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
out=$(trp_result_directory "$PWD/Artifacts/FittingRoom" Anny_Wardrobe_Fitted_Basics)
echo "$out"
e=Experiments/FittingRoom
py=.venv-anny/bin/python
"$py" "$e/export.py" Artifacts/SkirtMotion/2026-12-16_09-18-11Z_Anny_Chaos_kinematic_skirt_waist_36 "$out/Room" >"$out/skirts.log" 2>&1
"$py" "$e/stage8.py" "$out/Room" \
    Artifacts/GarmentOpening/2026-12-15_21-04-23Z_Anny_Teagan_Simon_fixed_seams \
    Artifacts/GarmentRelease/2026-12-16_05-11-38Z_Anny_Teagan_Simon_pairs_Chaos_release \
    Artifacts/TissueVolume/2026-12-16_06-58-33Z_Anny_arm_waist_paired_bands \
    Artifacts/TissueVolume/2026-12-16_06-58-51Z_Teagan_Simon_volume_Chaos_eight \
    Artifacts/GarmentMotion/2026-12-16_07-42-09Z_Teagan_32_34_seven_figures_moving_Chaos_T2 \
    Artifacts/GarmentMotion/2026-12-16_07-42-30Z_Anny_seven_figures_sliding_band_control \
    Artifacts/FitCacheMotion/2026-12-16_08-24-39Z_Teagan_Simon_cold_reload_combo_42 \
    Artifacts/FitCacheMotion/2026-12-16_08-26-08Z_Anny_20_Teagan_Simon_four_materials_960 >"$out/stage8.log" 2>&1
Experiments/FittedBasics/prepare.sh "$out"
if [[ ${1:-} == --comparisons ]]; then python3 "$e/comparisons.py" "$out/Room"; fi
(cd "$out"; sha256sum Room/* > Room.sha256)
