#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
p=Experiments/StockCloth
out=Artifacts/StockCloth/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Teagan_results
echo "$out"
mkdir "$out"
cp "$p"/{summary.py,probes.py} "$out/"
.venv-anny/bin/python "$out/summary.py" "$1" "$2" "$out/tables" "${@:3}" >"$out/log" 2>&1
timeout -k 4 90 "${BLENDER:-blender}" -b --factory-startup -t 2 -noaudio --python-exit-code 1 \
   -P "$out/probes.py" --python-expr 'import os,sys;sys.stdout.flush();sys.stderr.flush();os._exit(0)' \
   -- "$1" "$out/tables" "$out/tables" >>"$out/log" 2>&1
(cd "$out";sha256sum *.py log tables/* >SHA256SUMS)
