#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/../FrameCost/env.sh"
transfer=$lab/OutfitTransfer
export PYTHONPATH="$PWD/$cost:$PYTHONPATH"
