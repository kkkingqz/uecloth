#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/env.sh"
work=$(realpath -e "${1:?cache workspace}")
unset TRP_FRAME_SOCKET
# Run the second consumer from an isolated copy with no placement or source files.
for run in direct relocated; do
    dir="$work/$run"
    mkdir "$dir"
    cache="$work/package"
    code="$PWD/$dressing"
    if [[ $run == relocated ]]; then
        cp -r "$cache" "$dir/package"
        cp "$code"/{restore,package_io}.py "$dir/"
        cache="$dir/package"
        code=$dir
    fi
    "$py" -I -B "$code/restore.py" "$cache" "$dir/ue"
    "$tools/editor.sh" "$dir/ue/main" "$dir/ue/room" dressing
done
