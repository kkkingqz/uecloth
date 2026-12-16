#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/ue-env.sh
source Automation/result-directory.sh
label=TRP_Linux_x64_CubeDrop
root=G0-08
fit=false
zones=false
motion=false
sleeve=false
tune=false
shirts=false
combined=false
room=false
publishRoom=false
if [[ ${1:-} == --room-local || ${1:-} == --room ]]; then
    room=true
    root=FittingRoom
    label=TRP_Linux_x64_Anny_Interactive_Skirts_Local
    if [[ $1 == --room ]]; then
        publishRoom=true
        label=TRP_Linux_x64_Anny_Stages_8_9_Interactive
    fi
    data=$(realpath "${2:?Specify the exported Room directory}")
    test -f "$data/labs.txt"
    shift 2
fi
if [[ ${1:-} == --combined ]]; then
    combined=true
    shirts=true
    fit=true
    root=GarmentIntegration
    label=TRP_Linux_x64_Combined_Anny_A_to_E_Skin_Shirts_and_Bands
    data=$(realpath "${2:?Specify the combined-data.sh output directory}")
    shift 2
fi
response=false
if [[ ${1:-} == --response ]]; then
    response=true
    fit=true
    root=SkinVolume
    label=TRP_Linux_x64_Stage_B_Anny_A_Cuff_Volume_and_Slide
    trial=$(realpath "${2:?Specify the Anny A regional cuff trial}")
    shift 2
fi
if [[ ${1:-} == --shirts ]]; then
    shirts=true
    fit=true
    root=FittedShirt
    label=TRP_Linux_x64_Stage_A_Anny_A_to_E_Four_Shirt_Sizes
    data=$(realpath "${2:?Specify the shirt-demo-data.sh output directory}")
    shift 2
fi
if [[ ${1:-} == --tune ]]; then
    tune=true
    fit=true
    root=BodyStiffness
    label=TRP_Linux_x64_Anny_A_19_Stiffness_Zones_Live_Sleeve_and_Cuff
    trial=$(realpath "${2:?Specify the sleeve trial}")
    cuff=$(realpath "${3:?Specify the cuff trial}")
    shift 3
fi
if [[ ${1:-} == --sleeve ]]; then
    sleeve=true
    motion=true
    fit=true
    root=Elbow
    label=TRP_Linux_x64_Anny_A_Fitted_Sleeve_Elbow_Comparison
    trial=$(realpath "${2:?Specify the sleeve trial}")
    cuff=$(realpath "${3:?Specify the corrected cuff trial}")
    shift 3
fi
if [[ ${1:-} == --motion ]]; then
    motion=true
    fit=true
    root=SkinMotion
    label=TRP_Linux_x64_Anny_A_Whole_Skin_Three_Bands
    trial=$(realpath "${2:?Specify the motion results directory}")
    shift 2
fi
if [[ ${1:-} == --zones ]]; then
    zones=true
    fit=true
    root=SkinZones
    label=TRP_Linux_x64_Anny_A_Five_Regions_ChaosCloth
    shift
fi
if [[ ${1:-} == --fit ]]; then
    fit=true
    root=CuffScene
    label=TRP_Linux_x64_Anny_FullBody_Cuff_260_320mm
    shift
fi
if [[ ${1:-} == --plan ]]; then label="${label}_Plan"; fi
out=$(trp_result_directory "$PWD/Artifacts/$root" "$label")
echo "$out"
batch="$UE_ROOT/Engine/Build/BatchFiles"
jobs=${TRP_JOBS:-4}
if [[ ${1:-} == --plan ]]; then
    for target in TRP UnrealPak; do
        "$batch/Linux/Build.sh" "$target" Linux Development -Project="$PWD/TRP.uproject" \
            -NoUBA -MaxParallelActions="$jobs" -WriteOutdatedActions="$out/$target.json" \
            2>&1 | tee "$out/$target.log"
    done
    python3 - "$out" <<'PY'
import json, pathlib, sys
for path in sorted(pathlib.Path(sys.argv[1]).glob("*.json")):
    actions = json.loads(path.read_text())["Actions"]
    print(path.stem, len(actions), "actions")
PY
    exit 0
fi
if (( $# )); then echo 'Usage: package-linux.sh [--room DIR | --room-local DIR | --combined DIR | --response DIR | --shirts DIR | --fit | --zones | --motion DIR | --sleeve DIR CUFF_DIR | --tune DIR CUFF_DIR] [--plan]' >&2; exit 2; fi
./Automation/build.sh
if $fit; then
    if $response; then
        (cd "$trial"; sha256sum --quiet -c SHA256SUMS)
        data="$out/model"
        mkdir "$data"
        .venv-anny/bin/python Automation/fit-model.py "$(cat "$trial/input.txt")" "$data/Anny.trp" "$trial/Anny.zones" "$data/links.bin"
        echo "$trial" >"$out/trials.txt"
    elif $shirts; then
        (cd "$data/Shirts"; sha256sum --quiet -c SHA256SUMS)
    elif $tune; then
        for dir in "$trial" "$cuff"; do (cd "$dir"; sha256sum --quiet -c SHA256SUMS); done
        for f in input.txt regions.bin regions.txt display.bin; do cmp "$trial/$f" "$cuff/$f"; done
        grep -q 'sleeve=41 rows thickness=0.200 substeps=4' "$trial/run.log"
        data="$out/model"
        mkdir "$data"
        .venv-anny/bin/python Automation/fit-model.py "$(cat "$trial/input.txt")" "$data/Anny.trp" "$trial/Anny.zones" "$data/links.bin"
        printf '%s\n' "$trial" "$cuff" > "$out/trials.txt"
    elif $motion; then
        data="$trial/replay"
        (cd "$trial"; sha256sum --quiet -c SHA256SUMS)
        (cd "$data"; sha256sum --quiet -c SHA256SUMS)
        printf '%s\n' "$trial" > "$out/motion.txt"
        if $sleeve; then
            (cd "$cuff/replay"; sha256sum --quiet -c SHA256SUMS)
            cmp "$cuff/replay/Anny.trp" "$data/Anny.trp"
            cmp "$cuff/replay/links.bin" "$data/links.bin"
            printf '%s\n' "$cuff" >> "$out/motion.txt"
        fi
    elif $zones; then
        ./Automation/skin-check.sh >"$out/fit.log"
    else
        ./Automation/fit-check.sh >"$out/fit.log"
    fi
    if ! $motion && ! $tune && ! $shirts && ! $response; then data=$(head -n1 "$out/fit.log"); fi
fi
"$batch/RunUAT.sh" -NoCompileUAT -NoCompile BuildCookRun -project="$PWD/TRP.uproject" \
    -noP4 -unattended -platform=Linux -clientconfig=Development -build -skipbuildeditor \
    -ubtargs="-NoUBA -MaxParallelActions=$jobs" -cook -map=/Engine/Maps/Entry \
    -AdditionalCookerOptions="-nullrhi -SkipZenStore -CoreLimit=7 -NoZenAutoLaunch -ddc=(Local) -LocalDataCachePath=$PWD/DerivedDataCache" \
    -stage -pak -package -archive -archivedirectory="$out" -nodebuginfo \
    2>&1 | tee "$out/package.log"
test -f "$out/Linux/TRP.sh"
chmod +x "$out/Linux/TRP.sh"
cp Automation/check-linux.sh "$out/Linux/check-linux.sh"
if $room; then
    cp -r "$data" "$out/Linux/Room"
    cp Experiments/FittingRoom/{Anny.sh,controls.txt} "$out/Linux/"
    cp .venv-anny/lib/python*/site-packages/anny/data/mpfb2/LICENSE.md "$out/Linux/Room/MakeHuman.md"
    (cd "$out/Linux"; sha256sum Anny.sh controls.txt Room/* TRP.sh TRP/Content/Paks/* TRP/Binaries/Linux/TRP > SHA256SUMS)
elif $fit; then
    if ! $shirts; then cp "$data/Anny.trp" "$out/Linux/"; fi
    if $response; then
        cp "$data/links.bin" "$trial"/{regions.bin,regions.txt,display.bin,rig.bin,whole.bin} "$out/Linux/"
        cp Experiments/CuffResponse/{Anny.sh,README.md} "$out/Linux/"
        (cd "$out/Linux"; sha256sum Anny.* *.bin regions.txt TRP/Binaries/Linux/TRP >SHA256SUMS)
    elif $shirts; then
        mkdir "$out/Linux/Shirts"
        (cd "$data/Shirts"; cut -c67- SHA256SUMS | xargs cp --parents -t "$out/Linux/Shirts")
        cp "$data/Shirts/SHA256SUMS" "$out/Linux/Shirts/"
        if $combined; then
            cp Experiments/CombinedFit/{Anny.sh,README.md} "$out/Linux/"
        else
            cp Experiments/ShirtDemo/{Anny.sh,README.md} "$out/Linux/"
        fi
    elif $tune; then
        cp "$data/links.bin" "$trial"/{regions.bin,regions.txt,display.bin,rig.bin,whole.bin} "$out/Linux/"
        if [[ -f "$trial/fold.bin" ]]; then cp "$trial/fold.bin" "$out/Linux/"; fi
        mkdir "$out/Linux/Cuff"
        cp "$cuff"/{rig.bin,whole.bin} "$out/Linux/Cuff/"
        cp Experiments/BodyStiffness/{Anny.sh,README.md} "$out/Linux/"
    elif $motion; then
        cp "$data"/{links.bin,Anny.motion} "$trial/Anny.zones" "$out/Linux/"
        if $sleeve; then
            cp "$cuff/replay/Anny.motion" "$out/Linux/CorrectedElbow.motion"
            cp Experiments/FittedSleeve/{Anny.sh,README.md} "$out/Linux/"
        else
            cp Experiments/SkinMotion/{Anny.sh,README.md} "$out/Linux/"
        fi
    elif $zones; then
        cp "$data/Anny.zones" Experiments/SkinZones/{Anny.sh,README.md} "$out/Linux/"
    else
        cp Experiments/CuffScene/{Anny.sh,README.md} "$out/Linux/"
    fi
    mkdir -p "$out/Linux/Licenses"
    cp .venv-anny/lib/python*/site-packages/anny-*.dist-info/licenses/LICENSE "$out/Linux/Licenses/Anny.txt"
    cp .venv-anny/lib/python*/site-packages/anny/data/mpfb2/LICENSE.md "$out/Linux/Licenses/MakeHuman.md"
else
    cp Automation/run.sh Automation/result-directory.sh Automation/drop-report.py Experiments/G0-05/{config.json,README.md} "$out/Linux/"
fi
{
    basename "$out"
    git rev-parse HEAD
    git status --short
    cat "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor.version"
    echo
    (cd "$out/Linux" && sha256sum TRP/Binaries/Linux/TRP)
    if $room || $response; then (cd "$out/Linux"; sha256sum SHA256SUMS); fi
    if $shirts; then (cd "$out/Linux" && sha256sum Anny.sh Shirts/SHA256SUMS); fi
    if $tune; then (cd "$out/Linux" && sha256sum Anny.* *.bin Cuff/*.bin regions.txt); fi
    if $motion; then (cd "$out/Linux" && sha256sum Anny.* links.bin); fi
    if $sleeve; then (cd "$out/Linux" && sha256sum CorrectedElbow.motion); fi
} > "$out/Linux/build-info.txt"
(
    cd "$out"
    env -u LD_LIBRARY_PATH ./Linux/check-linux.sh -nullrhi
    if $room; then
        ./Linux/Anny.sh --check
        "$OLDPWD/Experiments/FittingRoom/check.sh" "$out"
        "$OLDPWD/Experiments/FittingRoom/check.sh" "$out" --stage8
        if ! $publishRoom; then exit 0; fi
    elif $fit; then
        mkdir check
        mode=TRPFitCheck
        if $motion || $tune || $shirts || $response; then mode=TRPFitPreview; fi
        env -u LD_LIBRARY_PATH timeout 180 ./Linux/Anny.sh -nullrhi -unattended -stdout -FullStdOutLogOutput \
            "-$mode=$PWD/check" > check/run.log 2>&1
        if $response; then
            ./Linux/Anny.sh --check >check/data.log
            test "$(grep -c 'TRP_CUFF_VIEW step=90' check/run.log)" = 6
            for settings in "0 depth=0 slide=0" "25 depth=0 slide=0" "50 depth=0 slide=0" "50 depth=5 slide=0" "50 depth=5 slide=1" "50 depth=3 slide=1"; do
                grep -Fq "TRP_CUFF_VIEW step=90 recovery=$settings " check/run.log
            done
        elif $shirts; then
            ./Linux/Anny.sh --check >check/data.log
            env -u LD_LIBRARY_PATH timeout 900 ./Linux/Anny.sh -nullrhi -unattended -stdout -FullStdOutLogOutput \
                -TRPGridCheck "-TRPFitPreview=$PWD/check" >check/grid.log 2>&1
            for body in A B C D E; do
                for size in 94 100 108 116; do
                    grep -Fq "TRP_GRID_VIEW body=$body width=$size step=90" check/grid.log
                done
            done
            if $combined; then
                env -u LD_LIBRARY_PATH timeout 480 ./Linux/Anny.sh -nullrhi -unattended -stdout -FullStdOutLogOutput \
                    -TRPLayerCheck "-TRPFitPreview=$PWD/check" >check/layers.log 2>&1
                test "$(grep -c 'TRP_LAYER_VIEW .*step=90' check/layers.log)" = 10
                grep -Fq 'index=1 step=90 body=A fabric=0 core=1 slide=2 volume=0 gravity=0 heat=1 depth=10' check/layers.log
                grep -Fq 'index=6 step=90 body=Bands fabric=0 core=1 slide=2 volume=3' check/layers.log
                grep -Fq 'index=9 step=90 body=B fabric=2 core=1 slide=1 volume=3 gravity=1' check/layers.log
                grep -Fq 'LogExit: Exiting.' check/layers.log
                if grep -m4 -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' check/layers.log; then exit 1; fi
            fi
            grep -Fq 'LogExit: Exiting.' check/grid.log
            if grep -m4 -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' check/grid.log; then exit 1; fi
        elif $tune; then
            env -u LD_LIBRARY_PATH timeout 180 ./Linux/Anny.sh --cuff -nullrhi -unattended -stdout -FullStdOutLogOutput \
                "-TRPFitPreview=$PWD/check" > check/cuff.log 2>&1
            for log in check/run.log check/cuff.log; do
                test "$(grep -c 'TRP_TUNE step=90' "$log")" = 7
                grep -Fq 'TRP_TUNE step=90 heat=1 baseline=1' "$log"
                grep -Fq 'TRP_TUNE step=90 heat=0 baseline=0 abdomen=9' "$log"
                grep -Fq 'LogExit: Exiting.' "$log"
                if grep -m4 -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$log"; then exit 1; fi
            done
        elif $motion; then
            if $sleeve; then
                env -u LD_LIBRARY_PATH timeout 120 ./Linux/Anny.sh --cuff -nullrhi -unattended -stdout -FullStdOutLogOutput \
                    "-TRPFitPreview=$PWD/check" > check/cuff.log 2>&1
                test "$(grep -c TRP_REPLAY check/cuff.log)" = 8
                grep -Fq 'LogExit: Exiting.' check/cuff.log
                if grep -m4 -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' check/cuff.log; then exit 1; fi
            fi
            grep -F TRP_REPLAY check/run.log > check/summary.txt
            test "$(wc -l < check/summary.txt)" = 8
            env -u LD_LIBRARY_PATH timeout 120 ./Linux/Anny.sh --fit -nullrhi -unattended -stdout -FullStdOutLogOutput \
                "-TRPFitPreview=$PWD/check" > check/zones.log 2>&1
            test "$(grep -c TRP_REGION_ACTIVE check/zones.log)" = 4
            grep -Fq 'LogExit: Exiting.' check/zones.log
            if grep -m4 -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' check/zones.log; then exit 1; fi
        elif $zones; then
            grep -F TRP_ZONES_COMPLETE check/run.log
            (cd check && sha256sum *.f32 > SHA256SUMS)
            OMP_NUM_THREADS=6 "$OLDPWD/.venv-anny/bin/python" "$OLDPWD/Automation/skin-report.py" check > check/summary.txt
        else
            grep -F TRP_FIT_CHECK_COMPLETE check/run.log
            "$OLDPWD/.venv-anny/bin/python" "$OLDPWD/Automation/fit-report.py" check > check/summary.txt
        fi
        grep -Fq 'LogExit: Exiting.' check/run.log
        if grep -m4 -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' check/run.log; then exit 1; fi
    else
        env -u LD_LIBRARY_PATH ./Linux/run.sh G0-05 --nullrhi
    fi
    if $room; then
        file="$(basename "$out").tar.gz"
        tar --exclude="Linux/TRP/Saved" --exclude="Linux/Engine/Saved" --exclude="Linux/Profiles" \
            --exclude="Linux/Measurements" -cf - Linux | gzip -1 > "$file"
        sha256sum "$file" > "$file.sha256"
        sha256sum -c "$file.sha256"
        tar -tzf "$file" > contents.txt
        grep -qx Linux/Anny.sh contents.txt
        grep -qx Linux/Room/labs.txt contents.txt
        exit 0
    fi
    tar --exclude="Linux/TRP/Saved" --exclude="Linux/Engine/Saved" -cf - Linux | gzip -1 > TRP-Linux-x86_64.tar.gz
    sha256sum TRP-Linux-x86_64.tar.gz > TRP-Linux-x86_64.tar.gz.sha256
    sha256sum -c TRP-Linux-x86_64.tar.gz.sha256
)
