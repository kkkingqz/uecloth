#!/usr/bin/env bash
set -euo pipefail
out=$1
for key in direct42 direct90 local42; do
    for k in B S T; do
        (
            cd "$out/$key/$k"
            zstd --quiet --long=27 -4 readback.bin
            expected=$(cut -d ' ' -f 1 readback.sha256)
            actual=$(zstd -dc readback.bin.zst | sha256sum | cut -d ' ' -f 1)
            [[ $actual == "$expected" ]]
            rm -- readback.bin
        )
    done
done
