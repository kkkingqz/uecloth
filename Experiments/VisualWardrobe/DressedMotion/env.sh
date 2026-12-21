#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/../DressingCache/env.sh"
cross=$lab/DressedMotion
cache=$root/2026-12-21_08-33-50Z_V09_6_1_Anny_B_L_Reusable_Dressing/checked/package
export PYTHONPATH="$PWD/$dressing:$PWD/$lab:$PYTHONPATH"
