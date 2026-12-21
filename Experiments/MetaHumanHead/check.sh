#!/usr/bin/env bash
# Usage: check.sh EXPORT_DIR [PROFILE ...]
# Runs the checks that need no MetaHuman data and no Unreal on an export from
# Automation/anny-metahuman.sh: neck seam on stand-in heads, assembly with a bent
# neck and, when Blender's Python module (bpy) is available, the Blender path.
set -euo pipefail
cd "$(dirname "$0")/../.."
export_dir=$(realpath "${1:?export directory}")
shift
python=${TRP_ANNY_PYTHON:-$PWD/.venv-anny/bin/python}
blender_python=${TRP_BPY_PYTHON:-}
profiles=("$@")
((${#profiles[@]})) || profiles=($(cd "$export_dir" && ls Anny_*_rig.npz | sed 's/Anny_\(.\)_rig.npz/\1/'))
for p in "${profiles[@]}"; do
    rig=$export_dir/Anny_${p}_rig.npz
    "$python" Experiments/MetaHumanHead/test_seam.py "$rig" "$export_dir/checks/$p/seam"
    "$python" Experiments/MetaHumanHead/test_assembly.py "$rig" "$export_dir/checks/$p/assembly" >"$export_dir/checks/$p/assembly.log"
    if [[ -n $blender_python ]]; then
        "$blender_python" Experiments/MetaHumanHead/test_blender.py "$rig" "$export_dir/checks/$p/blender" >"$export_dir/checks/$p/blender.log" 2>&1
        if [[ $p == A ]]; then
            "$python" Experiments/MetaHumanHead/test_neckline.py "$rig" "$export_dir/checks/$p/blender/assembled" \
                "$export_dir/checks/$p/neckline" >"$export_dir/checks/$p/neckline.log"
        fi
    fi
    echo "$p ok"
done
