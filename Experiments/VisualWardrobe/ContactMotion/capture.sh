#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
root=$PWD/Artifacts/VisualWardrobe
data=$root/2026-12-20_13-03-24Z_V02_5_Frame_Pacing_and_New_Motion/pack
out=${1:-$(trp_result_directory "$root" V03_5_UE_Anny_Motion_Layers)}
echo "$out"
git rev-parse HEAD >"$out/base"
sha256sum "$data"/* Source/TRP/Private/TissueLab/* Experiments/VisualWardrobe/TissueLab/editor.sh "$0" >"$out/inputs.sha256"
./Automation/build.sh >"$out/build.log" 2>&1
./Automation/smoke.sh >"$out/smoke.log" 2>&1
for run in primary repeat; do
    Experiments/VisualWardrobe/TissueLab/editor.sh "$data" check "$out/$run" -TRPTissueLayerCapture >"$out/$run.log" 2>&1
    grep TRP_TISSUE_CHECK_COMPLETE "$out/$run.log"
done
(cd "$out/primary"; sha256sum *.bin >../captures.sha256)
(cd "$out/repeat"; sha256sum --quiet -c ../captures.sha256)
sha256sum --quiet -c "$out/inputs.sha256"
echo complete
