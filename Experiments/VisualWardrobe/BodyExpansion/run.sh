#!/usr/bin/env bash
# V11.1, one fresh run per set. Supply the profile files explicitly.
set -euo pipefail
umask 077
if (( $# == 0 )); then
    echo "Usage: $0 profile1.json [profile2.json ...]" >&2
    exit 2
fi
files=()
for f in "$@"; do files+=("$(realpath -e "$f")"); done
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
lab=Experiments/VisualWardrobe
tools=$lab/BodyExpansion
generator=$lab/CharacterGenerator
out=$(realpath "$(trp_result_directory Artifacts/VisualWardrobe V11_1_Anny_2403_Unseen_Bodies)")
echo "$out"
export PYTHONDONTWRITEBYTECODE=1
git rev-parse HEAD >"$out/base"
mkdir "$out/body"
keys=()
for i in "${!files[@]}"; do
    key=New$((i+1))
    keys+=("$key")
    dir=$out/$key
    mkdir "$dir"
    python3 - "$key" "${files[i]}" <<'PY' >"$dir/request.json"
import json, sys
p = json.load(open(sys.argv[2]))
p['id'] = sys.argv[1]
print(json.dumps(p))
PY
    (time "$generator/run.sh" "$dir/request.json" --editor) >"$dir/generator.log" 2>&1
    generated=$(head -1 "$dir/generator.log")
    .venv-anny/bin/python "$generator/verify.py" "$generated" >"$dir/verify.log"
    cp -ar --reflink=auto "$generated/body/$key" "$out/body/"
    (time "$tools/shell.sh" "$out" "$key") >"$dir/shell.log" 2>&1
    (time "$tools/retarget.sh" "$out" "$key") >"$dir/gait.log" 2>&1
    (time "$tools/gravity.sh" "$out" "$key") >"$dir/gravity.log" 2>&1
    (source "$lab/OutfitTransfer/env.sh"
     time "$py" "$lab/BodyExpansion/placement.py" "$out" "$key") >"$dir/placement.log" 2>&1
    (time "$tools/cache.sh" "$out" "$key") >"$dir/cache.log" 2>&1
done
.venv-anny/bin/python "$tools/profiles.py" "$out" "${keys[@]}"
"$tools/check.sh" "$out" "${keys[@]}"
