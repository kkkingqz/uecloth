#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -e "$1")
for mode in parts whole alias control; do
    src=$mode
    flags=(-TRPMotionStream)
    if [[ $mode == parts ]]; then flags+=(-TRPStreamLayers); fi
    if [[ $mode == control ]]; then src=parts; flags+=(-TRPStreamControl); fi
    "$here/../TissueLab/editor.sh" "$out/$src" check "$out/$mode-run" "${flags[@]}" > "$out/$mode.log" 2>&1
    grep -E 'TRP_STREAM |TRP_TISSUE_CHECK_COMPLETE' "$out/$mode.log"
    grep -q TRP_TISSUE_CHECK_COMPLETE "$out/$mode.log"
done
for key in S B T; do
    cmp "$out/parts-run/$key.csv" "$out/whole-run/$key.csv"
    cmp "$out/parts-run/$key.csv" "$out/alias-run/$key.csv"
done
