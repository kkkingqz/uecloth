#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -e "$1")
for name in check repeat; do
    "$here/../TissueLab/editor.sh" "$out/pack" check "$out/$name" -TRPTissueHistory >"$out/$name.log" 2>&1
    grep -E 'TRP_HISTORY |TRP_TISSUE_CHECK_COMPLETE' "$out/$name.log"
    grep -q TRP_TISSUE_CHECK_COMPLETE "$out/$name.log"
done
(cd "$out/check"; sha256sum *.csv *.bin >../checks.sha256)
(cd "$out/repeat"; sha256sum --quiet -c ../checks.sha256)
