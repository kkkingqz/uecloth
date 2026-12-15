#!/usr/bin/env bash
# Run only after pipeline.py has returned success. Use the fresh output of every command.
set -euo pipefail
cd "$(dirname "$0")/../.."
export OPENBLAS_NUM_THREADS=1
p=Experiments/SimonShirt
py=.venv-anny/bin/python
fits=$(realpath "$1")
base=$(realpath "$2")
previous=$(realpath "$3")
test "$(grep -c ',done$' "$fits/runs.csv")" = 12
function stage_directory() {
    local log
    log=$("$@") || { echo "$log" >&2;return 1; }
    echo "$log" >&2
    printf '%s\n' "$log" | grep -m1 "^$PWD/Artifacts/SimonShirt/"
}
run=$(stage_directory "$p/run.sh" "$fits")
geo=$(stage_directory "$py" "$p/check.py" "$run" "$fits" "$base")
loc=$(stage_directory "$py" "$p/locations.py" "$run" "$fits" "$base" "$geo")
results=$(stage_directory "$py" "$p/results.py" "$fits" "$run" "$geo" "$loc" "$previous")
views=$(stage_directory "$p/review.sh" "$run" "$fits" "$base")
hem=$(stage_directory "$py" "$p/defects.py" "$run" "$fits" "$views/raster.so" "$base" "$loc")
archive=$(stage_directory "$py" "$p/pack.py" "$views" "$hem")
for folder in "$fits" "$geo" "$loc" "$results" "$views" "$hem";do
    (cd "$folder"
     find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum >SHA256SUMS
     sha256sum --quiet -c SHA256SUMS)
done
(cd "$run";sha256sum --quiet -c SHA256SUMS)
(cd "$archive";sha256sum -c archive.sha256)
