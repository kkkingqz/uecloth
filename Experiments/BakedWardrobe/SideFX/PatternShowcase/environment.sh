#!/usr/bin/env bash
# Source in a subshell. Paths use the original BakedWardrobe run names.
_sf7_here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
_sf7_repo=$(cd "$_sf7_here/../../../.." && pwd)
_sf7_base=${SF7_INPUTS:-$_sf7_repo/Artifacts/BakedWardrobe}
export py="$_sf7_repo/.venv-anny/bin/python"
export P0="$_sf7_base/2026-12-17_09-43-46Z_P0_Anny_B_S_T_60Hz"
export SF70_BASE="$_sf7_base/2026-12-17_16-43-38Z_SF7_0_Anny_S_Full_Body_Inner_Surface"
export AC="$_sf7_base/2026-12-17_17-14-28Z_SF7_1_1_to_5_Adaptive_Core_Anny_B_S_T"
export PREV="$_sf7_base/2026-12-17_17-39-58Z_SF7_Anny_S_Gravity_Motion_Support"
export DENSE="$_sf7_base/2026-12-18_13-59-37Z_SF7_Anny_S_137100_Outer_Surface"
export CONTACT="$_sf7_base/2026-12-18_17-25-03Z_SF7_Anny_S_Inertia_Chambers_and_Garment_Retention"
export SF7_PRESET="$_sf7_repo/Docs/Reports/BakedWardrobe/SF7_Preset_347/SF7_Anny_S_347.json"
export SF70="$DENSE" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export OCL_ICD_VENDORS="$_sf7_here/icd" HOUDINI_OCL_DEVICETYPE=GPU HOUDINI_OCL_DEVICENUMBER=0 HOUDINI_USE_HFS_OCL=0
export SHFS="$HOME/bin/sidefx/shfs" TMPDIR="$HOME/.cache/sidefx/tmp"
export HOUDINI_TEMP_DIR="$TMPDIR" TEMP="$TMPDIR" TMP="$TMPDIR"
unset DISPLAY WAYLAND_DISPLAY HFS PYTHONPATH HOUDINI_OCL_VENDOR PYTHONOPTIMIZE
unset _sf7_here _sf7_repo _sf7_base
