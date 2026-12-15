#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
: "${FREESEWING_ROOT:?Path to the directory containing node_modules}"
: "${ANNY_ROOT:?Path to the directory containing A.npz and topology.npz}"
P=Experiments/GarmentFitting
D=Artifacts/GarmentFitting/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Anny_A_Teagan_30_32_34
mkdir -p "$D"
echo "$D"
exec > >(tee "$D/series.log") 2>&1
# The Flatpak build hangs in audio shutdown here. Exit only after the Python
# script has completed and closed all data files. Python errors exit with 1.
blender_batch() {
    timeout -k 5 240 "${BLENDER:-blender}" -b --factory-startup -t 6 -noaudio \
        --python-exit-code 1 -P "$1" --python-expr 'import os,sys;sys.stdout.flush();sys.stderr.flush();os._exit(0)' -- "${@:2}"
}
mkdir "$D/scripts"
cp "$P"/*.{py,mjs,sh} "$D/scripts/"
sha256sum "$ANNY_ROOT"/{A.npz,topology.npz,measurements.csv} "$D"/scripts/*.{py,mjs,sh} >"$D/inputs.sha256"
(cd "$FREESEWING_ROOT" && find node_modules -type f -print0 |sort -z |xargs -0 sha256sum) >"$D/modules.sha256"
"${NODE:-node}" "$D/scripts/draft.mjs" "$FREESEWING_ROOT" "$D/drafts"
blender_batch "$D/scripts/controls.py"
for size in 32 30 34; do
    for repeat in 1 2 3; do
        dest="$D/Teagan_${size}_repeat_${repeat}"
        echo "$dest"
        blender_batch "$D/scripts/fit.py" "$ANNY_ROOT" "$D/drafts" "$dest" "$size" 18 120
    done
done
(cd "$D" && find . -type f ! -name series.log ! -name SHA256SUMS -print0 |sort -z |xargs -0 sha256sum > SHA256SUMS)
