#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
out=Artifacts/HybridCloth/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Anny_A_contact_"$3"
echo "$out"
mkdir -p "$out"
cp Experiments/HybridCloth/{probe.sh,contact.py} "$out"
for run in "${@:4}";do
    timeout -k 5 180 "${BLENDER:-blender}" -b --factory-startup -t 2 -noaudio --python-exit-code 1 \
      -P "$out/contact.py" --python-expr 'import os,sys;sys.stdout.flush();sys.stderr.flush();os._exit(0)' \
      -- "$1" "$2" "$run" "$out" >>"$out/run.log" 2>&1
done
(cd "$out";sha256sum * >SHA256SUMS)
