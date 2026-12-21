#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=$(realpath "$1")
for tag in wide check wide_repeat repeat; do
    args=()
    if [[ $tag == wide* ]]; then args+=(-TRPPoseTwist); fi
    if [[ $tag == repeat ]]; then src=check; else src=wide; fi
    if [[ $tag == *repeat ]]; then
        mkdir "$out/$tag"
        cp "$out/$src/rotations.bin" "$out/$tag/"
    fi
    "$here/editor.sh" "$out/$tag" "${args[@]}" >"$out/$tag.log" 2>&1
    grep TRP_POSE_COMPLETE "$out/$tag.log"
    if [[ $tag == *repeat ]]; then cmp "$out/$src/weights.bin" "$out/$tag/weights.bin"; fi
done
