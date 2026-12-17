#!/usr/bin/env bash
# SF2. Without arguments this creates and exports a new synthetic Houdini scene.
# --verify DIR only reads existing Houdini output and runs Blender in a new directory.
set -euo pipefail
umask 077
ulimit -c 0
unset DISPLAY WAYLAND_DISPLAY HFS SHFS PYTHONOPTIMIZE
export TMPDIR="$HOME/.cache/sidefx/tmp"
mkdir -p "$TMPDIR"
export TEMP="$TMPDIR" TMP="$TMPDIR" HOUDINI_TEMP_DIR="$TMPDIR" PYTHONDONTWRITEBYTECODE=1
export OPENBLAS_NUM_THREADS=1
source_dir=
if (( $# )); then
    if [[ $# != 2 || $1 != --verify ]]; then
        echo "usage: $0 [--verify DIR]" >&2
        exit 2
    fi
    source_dir=$(realpath -e "$2")
fi
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
e="$PWD/Experiments/BakedWardrobe/SideFX/Exchange"
py="$PWD/.venv-anny/bin/python"
blender=${BLENDER:-"$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"}
test -x "$blender"
"$py" -c 'import numpy'
out=$(trp_result_directory "$PWD/Artifacts/BakedWardrobe" SF2_SideFX_Hython_Alembic_Blender_60Hz)
echo "$out"
mkdir "$out/main"
cd "$out/main"
if [[ -z "$source_dir" ]]; then
    python3 "$e/produce.py" "$PWD" >produce.jsonl 2>producer.err
else
    cp "$source_dir"/{reference.npz,static.abc,wave.abc,repeat.abc,produce.jsonl,create.log,wave.log,repeat.log} .
    echo "$source_dir" >verified-from.txt
fi
for op in static wave repeat; do
    "$blender" -b -t 2 --factory-startup --python-exit-code 1 -P "$e/validate.py" -- "$op" >"check-$op.log" 2>&1
done
mkdir moved
cp wave.abc wave.blend reference.npz moved/
(
    cd moved
    "$blender" -b -t 2 --factory-startup wave.blend --python-exit-code 1 -P "$e/validate.py" -- reloaded >check.log 2>&1
    "$blender" -b -t 12 --factory-startup wave.blend --python-exit-code 1 -P "$e/preview.py" >preview.log 2>&1
)
"$py" "$e/summary.py"
sha256sum *.abc *.blend *.npz *.npy *.csv *.json moved/*.{abc,blend,csv,npy,png,mp4} >SHA256SUMS
if [[ -z "$source_dir" ]]; then sha256sum wave.hiplc >>SHA256SUMS; fi
sha256sum -c SHA256SUMS
