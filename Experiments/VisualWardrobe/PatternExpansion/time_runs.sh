#!/usr/bin/env bash
source "$(dirname "$0")/../MakeHuman/RigComparison/env.sh"
base=$(realpath -e "$1")
for key in oriented/B raised/S oriented/T; do
    grep -q 'verified W13_fast1' "$base/$key/audit.log"
    "$lab/PatternExpansion/live.sh" "$base/$key" timing >"$base/$key/timing.log" 2>&1
done
"$py" - "$base" <<'PY'
import sys
from pathlib import Path
from cost import run
from costs import read,save
root=Path(sys.argv[1])
records=[]
for trial,bodies in [('oriented','BT'),('raised','S')]:
    run(root/trial,bodies,('W13',))
    records.extend(read(root/trial/'timing.csv'))
save(root/'timing.csv',records)
PY
