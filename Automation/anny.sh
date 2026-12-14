#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python="$PWD/.venv-anny/bin/python"
out="$PWD/Artifacts/Anny/$(date -u +%Y%m%dT%H%M%S%NZ)"
mkdir -p "$out"
echo "$out"
{
    "$python" --version
    "$python" -m pip check
    "$python" -m pip freeze > "$out/requirements.txt"
    sha256sum Automation/anny-export.py Experiments/Anny/arm.html Experiments/Anny/Materials/*.png
    "$python" Automation/anny-export.py "$out"
    cd "$out"
    sha256sum arm.html *.npz summary.json > SHA256SUMS
    sha256sum -c SHA256SUMS
} 2>&1 | tee "$out/export.log"
