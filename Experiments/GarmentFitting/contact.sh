#!/usr/bin/env bash
# Keep the same cut and starting placement, isolate one collision setting.
set -euo pipefail
cd "$(dirname "$0")/../.."
: "${ANNY_ROOT:?provide Anny A}"
series=${1:?provide a completed base directory}
out=Artifacts/GarmentFitting/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Teagan_32_contact
echo "$out"
mkdir -p "$out"
for mode in no_body self_contact;do
    timeout -k 3 240 "${BLENDER:-blender}" -b --factory-startup -t 6 -noaudio \
        --python-exit-code 1 -P Experiments/GarmentFitting/fit.py \
        --python-expr 'import os,sys;sys.stdout.flush();sys.stderr.flush();os._exit(0)' \
        -- "$ANNY_ROOT" "$series/drafts" "$out/$mode" 32 18 120 "$mode" >"$out/$mode.log" 2>&1
    tail -1 "$out/$mode.log"
done
(cd "$out" && find . -type f ! -name SHA256SUMS -print0 |sort -z |xargs -0 sha256sum > SHA256SUMS)
