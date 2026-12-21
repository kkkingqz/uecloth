#!/usr/bin/env bash
# First two segments of the 390-frame route with the same worker as V09.6.7.
source "$(dirname "$0")/../OutfitTransfer/env.sh"
out=$(realpath -e "$1")
shift
if [[ $# == 0 ]]; then set -- B S T; fi
for profile in "$@"; do
    case "$profile" in B|S|T) ;; *) exit 2;; esac
    folder=$out/$profile
    package=$folder/fit/package
    dst=$folder/probe
    test ! -e "$dst"
    "$py" -I -B "$dressing/restore.py" "$package" "$dst"
    "$py" - "$package" "$dst" <<'PY'
from pathlib import Path
import sys
import numpy as np
from prepare_motion import write_pack
from package_io import Package
from TissueLab.layout import layout

cache,dst=map(Path,sys.argv[1:])
assert layout(Package(cache).get('body')['labels']) == (2403,12)
clips={key:np.load(dst.parent/'check'/(key+'.npy')) for key in ('stand','lift')}
frames=np.concatenate(list(clips.values()))
np.testing.assert_array_equal(frames,np.load(dst.parent/'check/joined.npy')[:90])
write_pack(cache,dst,{**clips,'whole':frames},2403)
np.save(dst/'joined.npy',frames)
(dst/'main/motion/joined.txt').write_text('reset stand\ncontinue lift\n')
(dst/'main/plan.txt').write_text(''.join(
    f'{uid}_fast0 {uid} joined full all base 90 4 4 1 1 0 3 0 999\n'
    for uid in ('W09_W21','W09_W44')))
PY
    g++ -O3 -fPIC -shared "$cost/volume.cpp" -o "$folder/volume.so"
    "$cost/editor.sh" "$dst" "$package" >"$dst/editor.log" 2>&1
    "$here/compile.sh" "$folder" >"$dst/compile.log" 2>&1
    "$py" "$cross/audit.py" "$package" "$dst" >"$dst/audit.log" 2>&1
    echo "$profile verified"
done
"$py" "$lab/MakeHuman/probe_summary.py" "$out" "$@"
