#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
out=$(realpath -e "$1")
for key in B New1 New2; do
    if [[ $key == B ]]; then
        phase=motion
        cache=Artifacts/wardrobe104/B/fit/package
    else
        phase=combined
        cache=$out/$(cat "$out/$key.trial")/$key/fit/package
    fi
    d=$out/$phase/$key
    "$motion_exp/live.sh" "$d" "$cache" "$phase" timing >"$d/timing.log" 2>&1
done
"$py" - "$out" <<'PY'
import sys
from pathlib import Path
from cost import run
out=Path(sys.argv[1])
for phase,keys,sets in [('motion',['B'],('W09_W21','W09_W44')),('combined',['New1','New2'],('W13',))]:
    run(out/phase,keys,sets,steps=247,phase=slice(55,216))
PY
