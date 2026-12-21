#!/usr/bin/env bash
# Replay the disclosed trials on the local research host, not the sealed first attempt.
source "$(dirname "$0")/env.sh"
out=$(realpath -m "$1")
mkdir "$out"
"$py" "$motion_exp/check_curve.py" "$out"
"$motion_exp/known.sh" "$out" B S T
"$motion_exp/static.sh" "$out"
"$motion_exp/pairs.sh" "$out"
"$motion_exp/clock_runs.sh" "$out"
"$motion_exp/summary.sh" "$out"
