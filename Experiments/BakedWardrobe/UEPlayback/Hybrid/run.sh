#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../../.."
room=$(realpath "$1")
dest=$(realpath -m "$2")
mode=${3:?sharp, blend or freeze}
shift 3
mkdir "$dest"
ulimit -c 0
Experiments/BakedWardrobe/UEPlayback/editor.sh "$room" check "-TRPSkirt=$mode" "-TRPSkirtExport=$dest" "$@" >"$dest/log" 2>&1
grep TRP_SURFACE_VERIFIED "$dest/log"
