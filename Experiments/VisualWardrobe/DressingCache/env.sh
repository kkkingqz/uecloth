#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/../OutfitContact/env.sh"
dressing=$lab/DressingCache
export PYTHONPATH="$PWD/$here:$PWD/$lab/FitCapacity:$PYTHONPATH"
