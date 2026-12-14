#!/usr/bin/env bash
# Create a unique, sortable directory. Add a counter only on a collision.
trp_result_directory() {
    local parent=$1 label=$2 base candidate counter=1
    mkdir -p "$parent" || return 1
    base="$parent/$(date -u +%Y-%m-%d_%H-%M-%SZ)_$label"
    candidate="$base"
    while ! mkdir "$candidate" 2>/dev/null; do
        if [[ ! -d "$candidate" ]]; then
            echo "Cannot create $candidate" >&2
            return 1
        fi
        counter=$((counter + 1))
        candidate="${base}_$counter"
    done
    printf '%s\n' "$candidate"
}
