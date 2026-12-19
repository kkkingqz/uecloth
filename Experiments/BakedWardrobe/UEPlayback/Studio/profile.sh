#!/usr/bin/env bash
# Sample total device memory separately. It includes other applications on this host.
set -euo pipefail
app=$(realpath "${1:?path to extracted Linux}")
out=$(realpath "${2:?existing study folder}")
test ! -e "$out/gpu.csv"
nvidia-smi -i 0 --query-gpu=timestamp,memory.used,utilization.gpu --format=csv,nounits -l 1 >"$out/gpu.csv" &
sampler=$!
trap 'kill "$sampler" 2>/dev/null || true' EXIT
env -u LD_LIBRARY_PATH "$app/Anny.sh" --profile -RenderOffscreen >"$out/path.txt"
dir=$(head -1 "$out/path.txt")
grep TRP_STUDIO_COMPLETE "$dir/run.log"
