#!/usr/bin/env bash
# Private, single-client Unix socket. Fail closed if either side stops.
set -euo pipefail
umask 077
socket_dir=$(mktemp -d "$HOME/.trp-frame-XXXXXXXX")
export TRP_FRAME_SOCKET=$socket_dir/ue
out=$1
.venv-anny/bin/python "$(dirname "$0")/pipeline.py" "$@" "$TRP_FRAME_SOCKET" >"$out/worker.log" 2>&1 &
worker=$!
cleanup() {
    if kill -0 "$worker" 2>/dev/null; then kill "$worker" || true; fi
    rm -f "$TRP_FRAME_SOCKET"
    rmdir "$socket_dir"
}
trap cleanup EXIT
until [[ -S $TRP_FRAME_SOCKET ]]; do kill -0 "$worker"; sleep .2; done
"$(dirname "$0")/../LengthTransfer/editor.sh" "$out/main" "$out/room"
wait "$worker"
