#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=$(realpath "$1")
for pass in check repeat; do
    mkdir "$out/$pass"
    cp -r "$out/input/." "$out/$pass/"
    TRP_RETARGET=1 TRP_PROFILE_WEIGHT_BITS=16 "$here/../BodyVariants/editor.sh" "$out/$pass" >"$out/$pass.log" 2>&1
    grep 'TRP_BODY_VARIANTS_COMPLETE' "$out/$pass.log"
    [[ $(grep -c 'TRP_RETARGET frames=' "$out/$pass.log") == 9 ]]
done
(cd "$out/check"; sha256sum */mesh.bin* >../results.sha256)
(cd "$out/repeat"; sha256sum --quiet -c ../results.sha256)
