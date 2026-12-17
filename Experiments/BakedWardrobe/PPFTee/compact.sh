#!/usr/bin/env bash
# Compress only the newly generated raw coordinate streams after analysis.
set -euo pipefail
for d in "$1"/*/*; do
    [[ -s "$d/detail.csv" && -s "$d/blender.csv" && -f "$d/status" ]] || continue
    (
        cd "$d"
        if [[ -s run/accepted.bin && ! -e run/accepted.bin.zst ]]; then
            sha256sum run/accepted.bin >accepted.sha256
            zstd -q -4 --long=27 run/accepted.bin
            test "$(zstd -dc run/accepted.bin.zst | sha256sum | cut -d' ' -f1)" = "$(cut -d' ' -f1 accepted.sha256)"
            rm -- run/accepted.bin
        fi
        if [[ -s run/vert_0.bin && ! -e frames.tar.zst ]]; then
            sha256sum run/vert_*.bin >frames.sha256
            tar -cf - run/vert_*.bin | zstd -q -4 --long=27 -o frames.tar.zst
            tar --use-compress-program=zstd -df frames.tar.zst
            rm -- run/vert_*.bin
        fi
    )
done
