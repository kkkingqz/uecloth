#!/usr/bin/env bash
# Content manifest for archiving the generated data independently of the workspace.
set -euo pipefail
cd "$(realpath -e "$1")"
shift
(( $# > 0 ))
for key in "$@"; do
    original=$(head -1 "$key/generator.log")
    sha256sum "$original/manifest.json" "$original/request.json"
    sha256sum "$key"/{request.json,gait/check/motion.bin,gait/segments.csv,fit/sources.json,fit/package/*}
    sha256sum "body/$key"/{topology,neutral,dense,bind_cm,Reserve,controls,rig,targets,basis}.npz
    sha256sum "body/$key"/{gravity,zero}/{trajectory.npz,audit.json,exit.json}
    sha256sum "body/$key/"*shape2_loose.npz
    sha256sum "pack/$key.bin" "gait/parts/$key.bin" "$key/live/main/plan.txt" "$key/live/main/motion/$key.bin"
    sha256sum "$key/live/"*_fast*/geometry.csv
done >inputs.sha256
sha256sum --quiet -c inputs.sha256
