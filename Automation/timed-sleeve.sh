#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/ue-env.sh
series=$2
[[ $series == sleeve || $series == timing || $series == fixed ]]
extra=()
if [[ $series == fixed ]]; then extra=(-TRPFixedClock);fi
if [[ ${3:-} == rigid ]]; then extra+=(-TRPRigidBody); fi
out=$(realpath "$1")/$series
mkdir "$out"
cp Artifacts/Sleeve/*_Elbow_45_100deg_Tight_Loose_finalists/{close,loose}.{bin,npz} "$out"
{
    echo name,fit,stretch,bend,friction,iterations,substeps,peak_delta,contact,drive,mount,thickness,separate,untangle,raise,pivot,hz,hitch_ms,gravity
    for fit in close loose; do
        bend=.97
        if [[ $fit == loose ]];then bend=1;fi
        if [[ $series == sleeve ]];then
            for g in 0 1;do
                for mu in 25 45 85;do
                    echo "$fit-Mu$mu-G$g,$fit,1,$bend,0.$mu,6,4,55,1,0.91,40,0.2,1,0,0,0,60,0,$g"
                done
            done
        else
            for hz in 30 60 120;do
                substeps=$((240/hz))
                if [[ $series == fixed ]];then substeps=4;fi
                echo "$fit-FPS$hz,$fit,1,$bend,0.45,6,$substeps,55,1,0.91,40,0.2,1,0,0,0,$hz,0,1"
            done
            for ms in 50 100;do
                echo "$fit-Hitch$ms,$fit,1,$bend,0.45,6,4,55,1,0.91,40,0.2,1,0,0,0,60,$ms,1"
            done
        fi
    done
} >"$out/trials.csv"
timeout --kill-after=10s 480 "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" -game \
    "-TRPSleeve=$out" "${extra[@]}" -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog \
    -stdout -FullStdOutLogOutput -NoLogTimes -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache" \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" > "$out/run.log" 2>&1
grep -Fq TRP_SLEEVE_COMPLETE "$out/run.log"
grep -Fq 'LogExit: Exiting.' "$out/run.log"
if grep -m3 -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:|too large dx size)' "$out/run.log";then exit 1;fi
(cd "$out"; sha256sum *.bin *.npz *.f32 *.csv >SHA256SUMS)
