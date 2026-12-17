#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
source Automation/result-directory.sh
out=$(trp_result_directory "$PWD/Artifacts/BakedWardrobe" P0_Anny_B_S_T_60Hz)
echo "$out"
exec >"$out/run.log" 2>&1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 TRP_ARM_ROWS=49
e=Experiments/BakedWardrobe
py=.venv-anny/bin/python
blender=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
if [[ ! -x "$blender" ]]; then blender=${BLENDER:-blender}; fi
"$py" "$e/export_bodies.py" "$out"
"$py" "$e/motions.py" "$out"
"$blender" -b --factory-startup -t 3 -noaudio --python-exit-code 1 -P "$e/surface.py" -- "$out" 1
"$blender" -b --factory-startup -t 3 -noaudio --python-exit-code 1 -P "$e/views.py" -- "$out"
"$py" "$e/patterns.py" "$out"
"$py" "$e/verify.py" "$out"
(cd "$out"; find B S T patterns -type f -print0 | sort -z | xargs -0 sha256sum > inputs.sha256
 sha256sum --quiet -c inputs.sha256)
echo "OK"
