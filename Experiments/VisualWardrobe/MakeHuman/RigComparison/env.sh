#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/../../OutfitTransfer/env.sh"
trial=$lab/MakeHuman/RigComparison
archive=$root/2026-12-21_10-43-13Z_V09_6_7_Anny_B_S_T_L_Outfit_Transfer_and_Return
export PYTHONPATH="$PWD/$transfer:$PYTHONPATH"
