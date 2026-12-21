#!/usr/bin/env bash
source "$(dirname "$0")/../OutfitTransfer/env.sh"
out=$(realpath -e "$1")
key=$2
dst=$out/$key
for step in build reuse; do
    "$py" -u - "$1" "$key" <<'PY' >"$dst/$step.log" 2>&1
import sys
from pathlib import Path
from build_cache import run
from package_io import valid_body
# Keep a project-relative spelling for the dressing-cache read audit.
root = Path.cwd()/'Artifacts/VisualWardrobe'/Path(sys.argv[1]).name
if not root.samefile(sys.argv[1]):
    raise ValueError('Run outside the VisualWardrobe artifact tree')
assert valid_body(sys.argv[2])
run(root.resolve()/sys.argv[2]/'fit', sys.argv[2], root/'body')
PY
done
"$py" "$dressing/tests.py" "$dst/fit/package" >"$dst/tests.log" 2>&1
"$py" "$lab/BodyExpansion/tracks.py" "$out" "$key" >"$dst/tracks.log" 2>&1
