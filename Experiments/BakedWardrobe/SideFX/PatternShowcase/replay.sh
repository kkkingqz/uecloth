#!/usr/bin/env bash
# Start in a new result directory with the S environment loaded. Never overwrite existing trials.
set -eu
v=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$v/../../../.." && pwd)
export patt="$repo/Patterns/Womenswear"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
: "${DENSE:?}" "${CONTACT:?}" "${P0:?}" "${AC:?}" "${SF70_BASE:?}" "${SF7_PRESET:?}" "${py:?}"
export SF70="$DENSE"
ulimit -c 0
case "$1" in
prepare)
    mkdir block0 block1 block2
    cmp "$SF7_PRESET" "$CONTACT/preset.json"
    cp "$SF7_PRESET" preset.json
    ln -s "$DENSE/rig.npz" .
    for block in 0 1; do
        (cd "block$block"; ln -s "$DENSE/surface.npz" .; "$py" "$v/motion.py" "$block")
    done
    ln -s "$CONTACT/targets.npz" block2/targets.npz
    ln -s "$CONTACT/inertia" block2/free
    echo '{"rapid_squats":[121,141],"reversals":[262,175]}' >block2/clips.json
    g++ -shared -std=c++17 -fPIC -O3 -fopenmp -I"$repo/Automation" -I"$repo/Experiments/GarmentRelease" "$v/pairs.cpp" -o pairs.so
    PYTHONPATH="$PWD/libs" "$py" "$v/patterns.py"
    PYTHONPATH="$PWD/libs" "$py" "$v/place.py"
    ;;
profile)
    export SF7_PRESET="$PWD/preset.json"
    for n in 1 8 16 32; do
        test "$n" = 1 && tag=measure_1 || tag=stack_$n
        (cd block2; python3 "$v/launch.py" W21 --threads "$n" --steps 36 --directory "$tag")
    done
    "$py" "$v/timings.py" block2/measure_1 block2/stack_*
    "$py" "$v/benchmark.py" block2/measure_1 block2/stack_*
    ;;
solve)
    export SF7_PRESET="$PWD/preset.json"
    shift
    for trial in "$@";do
        (cd "${trial%/*}"; python3 "$v/launch.py" "${trial#*/}" --threads 16)
    done
    ;;
audit)
    "$py" "$v/measure.py" "$2" W09 W21 W30 W44 W49
    "$py" "$v/summary.py"
    ;;
render)
    unset SHFS OCL_ICD_VENDORS
    shift
    "${BLENDER:-$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender}" \
        -b -t 8 --factory-startup --python-exit-code 1 -P "$v/record.py" -- "$@"
    ;;
encode)
    python3 "$v/encode.py"
    ;;
*) exit 2;;
esac
