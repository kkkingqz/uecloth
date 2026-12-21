#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
export TRP_W44_FRONT=soft
if [[ $1 == */timing ]]; then export TRP_FRAME_TIMING=1; fi
out=$(realpath -e "$1")
if [[ $# == 2 ]]; then cache=$(realpath -e "$2"); export TRP_TRANSFER=1; fi
socket_dir=$(mktemp -d "$HOME/.trp-fit-XXXXXXXX")
export TRP_FRAME_SOCKET=$socket_dir/ue
"$py" -u "$cost/worker.py" "$cache" "$out" "$TRP_FRAME_SOCKET" >"$out/worker.log" 2>&1 &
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
