#!/usr/bin/env bash
# Post-process an existing recording. Does not launch UE or rewrite the room.
set -euo pipefail
cd "$(dirname "$0")/../.."
source Automation/result-directory.sh
root=$(realpath "${1:?Anny ABNO fitted basics directory}")
motion=$(realpath "${2:?Recorded move__A directory}")
out=$(trp_result_directory "$PWD/Artifacts/FittingRoom" Anny_A_Cached_Fit_Surface_Attachment_vs_Recorded_Chaos)
echo "$out"
B=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
e=Experiments/FittedBasics
export OPENBLAS_NUM_THREADS=1
(cd "$root" && sha256sum --quiet -c Room.sha256) >"$out/checksums.log" 2>&1
sha256sum "$motion"/basic_*_A.{walk,lean} "$root/motion.csv" >"$out/inputs.sha256"
ln -s "$root/Room" "$out/Room"
g++ -std=c++17 -fPIC -O3 -shared -IAutomation Experiments/GarmentRelease/contacts.cpp \
    -o "$out/contacts.so" >"$out/compiler.log" 2>&1
measure_recording() {
    .venv-anny/bin/python "$e/measure.py" "$out" --motion "$1" >"$out/$2.csv" 2>"$out/measure-$2.log"
}
measure_recording "$motion" reference
cmp "$root/motion.csv" "$out/reference.csv"
for mode in face patch; do
    "$B" -b -t 2 -noaudio --factory-startup --python-exit-code 1 -P "$e/attachment.py" \
        -- "$root" "$motion" "$out/$mode" "$mode" >"$out/$mode.log" 2>&1
    measure_recording "$out/$mode" "$mode"
done
.venv-anny/bin/python "$e/attachment_summary.py" "$out" "$motion" > "$out/summary.csv"
