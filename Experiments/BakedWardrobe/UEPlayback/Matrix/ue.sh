#!/usr/bin/env bash
# From the matrix directory. Use a separate shell from the Houdini environment.
set -euo pipefail
matrix=$(cd "$(dirname "$0")" && pwd)
mod=$(dirname "$matrix")
repo=$(cd "$mod/../../.." && pwd)
w="$mod/Wardrobe"
py="$repo/.venv-anny/bin/python"
p0="$repo/Artifacts/BakedWardrobe/2026-12-17_09-43-46Z_P0_Anny_B_S_T_60Hz"
export PYTHONPATH="$PWD/S/libs:$mod:$w" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
key=$1
out="$PWD/UE/$key"
src="$PWD/$key"
if [[ $key != S ]];then
    mkdir -p "$out/original"
    for lib in "$mod/Hybrid/gaps" "$w/compare"; do
        g++ -shared -std=c++17 -fPIC -O3 -fopenmp -I"$repo/Automation" -I"$repo/Experiments/GarmentRelease" "$lib.cpp" -o "$out/$(basename "$lib").so"
    done
    "$py" -u "$matrix/assemble.py" "$PWD" "$p0" "$key" >"$out/assemble.log" 2>&1
fi
for code in W09 W21 W30 W44 W49;do
    args=("-TRPBody=$key" "-TRPGarment=$code")
    trial="$out/$code"
    dynamic="$PWD/Room/$key/$code/support.bin"
    if [[ $code = W09 && ! -s $dynamic ]];then
        original=$trial
        log="$out/check09.log"
    elif [[ ! -s $dynamic ]];then
        original=$trial
        log="$trial/log"
    else
        original="$out/original/$code"
        log="$original/log"
    fi
    if [[ $key != S ]];then
        if ! grep -q 'TRP_SURFACE_VERIFIED 2247' "$log" 2>/dev/null;then
            mkdir -p "$original"
            "$mod/editor.sh" "$PWD/Room" check "${args[@]}" "-TRPSkirtExport=$original" >"$log" 2>&1
        fi
        grep 'TRP_SURFACE_VERIFIED 2247' "$log"
        grep 'TRP_MATRIX_SWITCH_OK' "$log"
        if [[ -s $dynamic ]] && ! grep -q 'TRP_SURFACE_VERIFIED 2247' "$trial/log" 2>/dev/null;then
            "$mod/Hybrid/run.sh" "$PWD/Room" "$trial" blend "${args[@]}"
        fi
        "$py" "$w/contacts.py" "$src" "$out" "$code" > "$out/contacts$code.log" 2>&1
    fi
    echo "$(date -u +%FT%TZ) Verified $key $code"
    for mode in ref blend;do
        flags=()
        if [[ $mode = blend ]];then
            if [[ ! -s $dynamic ]];then continue;fi
            flags=(-TRPSkirt=blend)
        fi
        dst="$PWD/Vulkan/${key}_${code}_${mode}"
        if ! grep -q 'TRP_SURFACE_CAPTURED' "$dst.log" 2>/dev/null;then
            "$mod/editor.sh" "$PWD/Room" capture "$dst" "${args[@]}" "${flags[@]}" >"$dst.log" 2>&1
        fi
        grep TRP_SURFACE_CAPTURED "$dst.log"
    done
done
