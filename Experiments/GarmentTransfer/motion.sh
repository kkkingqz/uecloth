#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
source Automation/ue-env.sh
p=Experiments/GarmentTransfer
out="$PWD/Artifacts/GarmentTransfer/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Teagan_glide_motion"
echo "$out"
mkdir -p "$out"
cp "$p"/{series.md,motion.sh} Source/TRPCylinder/Private/HybridCloth.cpp "$out"
base=$(realpath "$1")
echo "$base" >"$out/transfer.txt"
manifest="$(cat "$base/source.txt")/frozen.sha256"
# The first series predates the separate replay probe appended after the driver.
grep -v '/HybridCloth.cpp$' "$manifest" | sha256sum --quiet -c -
frozen=$(awk '/\/HybridCloth.cpp$/{print $1}' "$manifest")
actual=$(sha256sum "$out/HybridCloth.cpp" | cut -d' ' -f1)
if [[ "$actual" != "$frozen" ]];then
    sed '/^#include "GarmentTransfer.inl"$/d' "$out/HybridCloth.cpp" >"$out/driver-only.cpp"
    echo "$frozen  $out/driver-only.cpp" | sha256sum --quiet -c -
fi
sha256sum Binaries/Linux/libUnrealEditor-TRPCylinder.so >"$out/module.sha256"
# Freeze the original A rim indices. World-coordinate cuts lose vertices on taller bodies.
sed -e '/^cuff=rim/i ref=np.load("Artifacts/StockCloth/2026-12-15_17-36-30-064308051Z_Anny_A_Teagan_32_34_scenario/"+size+".npz")\nassert np.array_equal(g["tri"],ref["tri"]) and np.array_equal(g["uv"],ref["uv"])' \
    -e 's/base\[rim,/ref["x"][rim,/g' Experiments/StockCloth/measure.py >"$out/measure.py"
observe(){
    local path=$1 src=$2
    mkdir "$path/check"
    timeout -k 5 600 "${BLENDER:-blender}" -b --factory-startup -t 2 -noaudio --python-exit-code 1 \
      -P "$out/measure.py" --python-expr 'import os,sys;sys.stdout.flush();sys.stderr.flush();os._exit(0)' \
      -- "$src" "$src" "$path" "$path/check" >"$path/check.log" 2>&1
    (cd "$path";sha256sum check/* profile.csv trace*.bin editor.log arguments.txt >SHA256SUMS)
}
pids=()
for label in D F A;do
    for track in common paths;do
        for size in 32 34;do
            input="$base/$label/paths"
            run="$out/${label}_${track}_${size}_glide_720steps"
            echo "$run"
            mkdir "$run"
            (cd "$input";sha256sum --quiet -c SHA256SUMS)
            args=("$PWD/TRP.uproject" -game "-TRPHybrid=$run" "-HybridInput=$input/$size.bin" "-HybridTrack=$input/$track.bin" "-ModeTRP=2" "-StepsTRP=720"
  -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog -NoZenAutoLaunch "-ddc=(Local)" -NoLogTimes
  "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False"
  -stdout -FullStdOutLogOutput "-abslog=$run/editor.log" -corelimit=6 -useallavailablecores=false -NoLiveCoding)
printf '%q ' "${args[@]}" >"$run/arguments.txt"
timeout -k 8 180 "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "${args[@]}" >"$run/console.log" 2>&1
grep -F 'TRP_HYBRID_COMPLETE' "$run/console.log"
if grep -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$run/console.log";then exit 1;fi
            observe "$run" "$base/$label/$track" &
            pids+=($!)
            if (( ${#pids[@]}>=3 ));then
                wait "${pids[0]}"
                pids=("${pids[@]:1}")
            fi
        done
    done
done
for pid in "${pids[@]}";do wait "$pid";done
