#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ${1:-} == --check ]]; then exec sha256sum --quiet -c SHA256SUMS; fi
if [[ ${1:-} == --gpu-test ]]; then
    shift
    dest="$PWD/Measurements/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Vulkan_Anny_A"
    mkdir -p "$dest"
    echo "$dest"
    head -n 2 build-info.txt >"$dest/summary.txt"
    for case in catalog:narrow70_A motion:motion_teagan32_A combo:combo_simon34_A; do
        key=${case#*:}
        echo "$key"
        if ! timeout -k 15s 240s ./Anny.sh "-TRPStudy=${case%:*}" "-TRPPair=$key" -TRPGpuRun \
            "-TRPGpuOut=$dest/$key.csv" -NoVSync -unattended -NoCrashDialog -stdout -FullStdOutLogOutput -NoLogTimes \
            "$@" >"$dest/$key.log" 2>&1 || ! grep -q 'TRP_GPU_COMPLETE' "$dest/$key.log"; then
            grep -E 'TRP_RENDER|TRP_GPU|: Error:' "$dest/$key.log" | tail -8 >&2 || true
            echo "Нет валидного замера. Нужен аппаратный Vulkan и метки времени GPU. Журнал $dest/$key.log" >&2
            exit 1
        fi
        test "$(wc -l <"$dest/$key.csv")" = 241
        grep -E 'TRP_RENDER|TRP_GPU_COMPLETE' "$dest/$key.log" | tee -a "$dest/summary.txt"
    done
    exit 0
fi
exec ./TRP.sh "-TRPFittingRoom=$PWD/Room" "-TRPProfiles=$PWD/Profiles" \
    -sm5 -windowed -ResX=1440 -ResY=900 -nosound -NoSplash "$@"
