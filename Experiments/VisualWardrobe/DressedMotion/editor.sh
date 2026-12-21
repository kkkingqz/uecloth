#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$(realpath -e "$1")
socket_dir=$(mktemp -d "$HOME/.trp-fit-XXXXXXXX")
export TRP_FRAME_SOCKET=$socket_dir/ue
"$py" -u "$cross/live.py" "$cache" "$out" "$TRP_FRAME_SOCKET" >"$out/worker.log" 2>&1 &
worker=$!
cleanup() {
    if kill -0 "$worker" 2>/dev/null; then kill "$worker" || true; fi
    rm -f "$TRP_FRAME_SOCKET"
    rmdir "$socket_dir"
}
trap cleanup EXIT
until [[ -S $TRP_FRAME_SOCKET ]]; do kill -0 "$worker"; sleep .2; done
"$tools/editor.sh" "$out/main" "$out/room" motion
wait "$worker"
