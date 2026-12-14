#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
out=$(realpath "$1")
src=$(cat "$out/input.txt")
(cd "$src"; sha256sum --quiet -c SHA256SUMS; grep -qx A profile.txt)
OMP_NUM_THREADS=6 .venv-anny/bin/python Automation/skin-motion-report.py "$out" | tee "$out/report.txt"
.venv-anny/bin/python Automation/fit-model.py "$src" "$out/replay/Anny.trp" "$out/Anny.zones" "$out/replay/links.bin"
(cd "$out/replay"; sha256sum Anny.trp Anny.motion links.bin > SHA256SUMS)
