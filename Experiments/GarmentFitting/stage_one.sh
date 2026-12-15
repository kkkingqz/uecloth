#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
: "${ANNY_ROOT:?provide Anny A}"
base=$1
study=$2
paired=$3
trial=$4
transfer=$5
materials=$6
surface=$7
paths=$8
p=Experiments/GarmentFitting
out=Artifacts/GarmentFitting/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Stage1_Anny_A_Teagan_Simon
echo "$out"
mkdir -p "$out"/{avatar,scripts,surfaces}
exec > >(tee "$out.log") 2>&1
for r in "$base" "$study" "$paired" "$trial" "$transfer" "$materials" "$surface" "$paths";do
    (cd "$r" && sha256sum --quiet -c SHA256SUMS)
    echo "$r" >>"$out/sources.txt"
done
cp "$ANNY_ROOT"/{A.npz,topology.npz,profile.txt,measurements.csv} "$out/avatar/"
cp -r "$base/drafts" "$base/modules.sha256" "$paired/cache" "$out/"
cp "$surface"/*_{continuous,fine,paired}_{120,420}.npz "$out/surfaces/"
cp "$p"/*.{py,sh,mjs} "$out/scripts/"
cp Docs/Reports/GarmentFitting/dimensions.csv "$out/"
.venv-anny/bin/python "$p/hold_summary.py" "$out/avatar" "$study" "$paired" "$trial" "$transfer" \
    "$materials" "$surface" "$paths" "$out/results"
timeout -k 4 90 "${BLENDER:-blender}" -b --factory-startup -t 3 -noaudio --python-exit-code 1 \
    -P "$out/scripts/clearance.py" --python-expr 'import os,sys;sys.stdout.flush();sys.stderr.flush();os._exit(0)' \
    -- "$out/avatar" "$out/surfaces" "$out/results/clearance.csv"
.venv-anny/bin/python "$p/hold_views.py" "$out/surfaces" "$out/results/Teagan.png"
(cd "$out" && find . -type f ! -name SHA256SUMS -print0 |sort -z |xargs -0 sha256sum >SHA256SUMS && sha256sum --quiet -c SHA256SUMS)
