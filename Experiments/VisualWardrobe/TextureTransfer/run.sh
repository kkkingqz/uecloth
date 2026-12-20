#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
source Automation/result-directory.sh
body="$PWD/Artifacts/VisualWardrobe/2026-12-20_09-03-23Z_V01_1_Anny_B_S_T_Rest_Skeleton"
matrix="$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments"
blender=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
py="$PWD/.venv-anny/bin/python"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH="$matrix/S/libs"
work=$(trp_result_directory "$PWD/Artifacts/VisualWardrobe" Anny_S_B_T_Body_and_Garment_Texture_Transfer_v1)
echo "$work"
exec >"$work/run.log" 2>&1
"$py" "$here/prepare.py" "$body" "$matrix" "$work"
"$blender" -b --factory-startup -t 1 -noaudio --python-exit-code 1 -P "$here/meshes.py" -- "$work/source" "$work/check"
"$py" "$here/package.py" "$work" "$PWD/.venv-anny/lib/python3.14/site-packages"
(cd "$work"; { sha256sum *.zip; (cd Body/Meshes; sha256sum *.glb); } > SHA256SUMS)
echo complete
