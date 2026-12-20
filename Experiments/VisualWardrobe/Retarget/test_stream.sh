#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=$(realpath "$1")
editor=$here/../BodyVariants/editor.sh
export TRP_PROFILE_WEIGHT_BITS=16 TRP_RETARGET=1
python3 "$here/isolate.py" "$out"
"$editor" "$out/single" >"$out/single.log" 2>&1
grep 'TRP_RETARGET frames=181 samples=4' "$out/single.log"
for kind in motion skinned; do
    file=T/mesh.bin.$kind
    tail -c "$(stat -c%s "$out/single/$file")" "$out/check/$file" | cmp - "$out/single/$file"
done
if "$editor" "$out/truncated" >"$out/truncated.log" 2>&1; then exit 1; fi
grep TRP_BODY_VARIANTS_FAILED "$out/truncated.log"
