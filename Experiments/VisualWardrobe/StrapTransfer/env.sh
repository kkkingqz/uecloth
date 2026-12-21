#!/usr/bin/env bash
source "$(dirname "${BASH_SOURCE[0]}")/../ContinuousOutfit/env.sh"
strap=$lab/StrapTransfer
export PYTHONPATH="$PWD/$route:$PYTHONPATH"
unset TRP_W21_TEST
