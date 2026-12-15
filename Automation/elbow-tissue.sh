#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/ue-env.sh
out=$(realpath "$1")/arm
extra=(-TRPSleeveTissue)
if [[ ${2:-} == display ]]; then
    dst=$(realpath "$1")/display
    mkdir "$dst"
    cp "$out"/*.{bin,npz} "$dst/"
    cp "$out"/*-T0.f32 "$dst/"
    grep -v -- "-T0," "$out/trials.csv" > "$dst/trials.csv"
    out=$dst
    extra+=(-TRPSleeveDisplay)
elif [[ ${2:-} == half ]]; then
    extra+=(-TRPSleeveHalf)
elif [[ ${2:-} == repeats ]]; then
    dst=$(realpath "$1")/independent-rigid-repeats
    mkdir "$dst"
    cp "$out"/*.{bin,npz} "$dst/"
    grep -v -- "-T0," "$out/trials.csv" > "$dst/trials.csv"
    out=$dst
    extra=()
fi
sha256sum Binaries/Linux/libUnrealEditor-TRP.so >"$out/module.sha256"
timeout --kill-after=10s 480 "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" -game \
    "-TRPSleeve=$out" -TRPFixedClock -TRPRigidBody "${extra[@]}" -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog \
    -stdout -FullStdOutLogOutput -NoLogTimes -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache" \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" >"$out/run.log" 2>&1
grep -Fq TRP_SLEEVE_COMPLETE "$out/run.log"
grep -Fq 'LogExit: Exiting.' "$out/run.log"
if grep -m3 -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:|too large dx size)' "$out/run.log";then exit 1;fi
(cd "$out"; sha256sum *.bin *.npz *.f32 *.csv >SHA256SUMS)
