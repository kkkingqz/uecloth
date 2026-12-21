#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/../OutfitContact/env.sh"
export PYTHONPATH="$PWD/$here:$PYTHONPATH"
lab94=$lab/FabricEditor
prev94=$root/2026-12-21_06-54-42Z_V09_3_Anny_S_B_T_Chaos_Outfit_Contact
export TRP_CONTACT=$(realpath -e "$prev94") TRP_AX=$(realpath -e "$ax") TRP_H=$(realpath -e "$h") TRP_C5=$(realpath -e "$c5")
