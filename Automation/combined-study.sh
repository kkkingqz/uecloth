#!/usr/bin/env bash
# Usage: combined-study.sh GRID DEMO_DATA BAND_TRIAL [Linux game directory]
# Read a case name and the optional solver switches on each line of stdin.
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/ue-env.sh
source Automation/result-directory.sh
grid=$(realpath "${1:?shirt-grid.sh results}")
base=$(realpath "${2:?shirt-demo-data.sh results}")/Shirts
cuff=$(realpath "${3:?full-body band trial}")
label=${TRP_STUDY_NAME:-Anny_Shirt_and_Band_Contact_Study}
[[ $label =~ ^[a-zA-Z0-9_-]+$ ]] || exit 2
out=$(trp_result_directory "$PWD/Artifacts/GarmentIntegration" "$label")
echo "$out"
exec >"$out/study.log" 2>&1
for path in "$grid" "$base" "$cuff"; do (cd "$path"; sha256sum --quiet -c SHA256SUMS); done
cmd=("$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" -game -NoZenAutoLaunch "-ddc=(Local)"
    -LocalDataCachePath="$PWD/DerivedDataCache" "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False")
if [[ -n ${4:-} ]];then cmd=("$(realpath "$4")/TRP.sh"); unset LD_LIBRARY_PATH; fi
export OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=1
for pair in shirt-intersections:inspect skin-intersections:bandcheck cuff-gap:gap core-intersections:corecheck; do
    g++ -std=c++17 -O3 -fopenmp "Automation/${pair%:*}.cpp" -o "$out/${pair#*:}"
done
cat > "$out/inputs.txt"
while read -r name switches; do
    [[ $name =~ ^[a-zA-Z0-9-]+$ ]] || exit 2
    dir=$out/$name
    mkdir "$dir"
    read -ra args <<< "$switches"
    if [[ $name == Bands* ]];then
        cp "$cuff"/{Anny.trp,whole.bin,regions.bin,regions.txt,rig.bin,rig.npz,input.txt} "$dir"
        if [[ $name == *Sparse* ]]; then .venv-anny/bin/python Automation/decimate-skin.py "$dir";fi
    else
        IFS=- read -r label body width fabric <<< "$name"
        [[ $body =~ ^[A-E]$ && $width =~ ^(94|100|108|116)$ && $fabric =~ ^(sport|stretch|cotton|woven|length02|length10|length20)$ ]] || exit 2
        cut=$grid/$body/width-$width
        cp "$base/$body"/{Anny.trp,regions.bin,regions.txt,sleeves.bin,whole.bin} "$dir"
        cp "$cut"/{rig.bin,shirt.bin,shirt.npz,former.bin,input.txt} "$dir"
        cp "$cut/$fabric"/{fit.bin,fit.json} "$dir"
        if [[ $switches == *-TRPGrain* ]];then .venv-anny/bin/python Automation/shirt-grain.py "$dir" "$cut/pattern.json";fi
        if [[ $switches == *-TRPReinforce=* ]];then .venv-anny/bin/python Automation/shirt-reinforcement.py "$dir";fi
        if [[ $switches == *-TRPPanelLoad* ]]; then
            .venv-anny/bin/python Automation/panel-gravity.py "$dir" "${label%[124]}"
        fi
        if [[ $switches == *-TRPShoulderK=* || $switches == *-TRPShoulderMode=* ]]; then
            python3 -c 'import json,sys; print(*json.load(open(sys.argv[1]))["support_ids"],sep="\n")' "$dir/fit.json" >"$dir/shoulders.txt"
        fi
        args+=(-TRPShirtDamping=.025 -TRPShirt -TRPShirtBend=.95)
        if [[ $switches != *-TRPShirtEdge=* ]];then args+=(-TRPShirtEdge=.78);fi
        if [[ $switches != *-TRPShirtCarry=* ]];then args+=(-TRPShirtCarry=.12);fi
        if [[ $label != World* ]];then args+=(-TRPShirtReference=44);fi
    fi
    echo "$name"
    if ! timeout --kill-after=10s 480 "${cmd[@]}" "-TRPFit=$dir/Anny.trp" "-TRPWhole=$dir" "${args[@]}" \
        -TRPMotion -TRPRegionalDrive -TRPThickness=.2 -TRPSubsteps=4 -nullrhi -nosound -unattended \
        -nosplash -nop4 -NoCrashDialog -stdout -FullStdOutLogOutput -NoLogTimes >"$dir/run.log" 2>&1 ||
        ! grep -q TRP_WHOLE_COMPLETE "$dir/run.log" || ! grep -q 'LogExit: Exiting.' "$dir/run.log" ||
        grep -m4 -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:|too large dx size)' "$dir/run.log"; then
        echo "$name" >>"$out/failed.txt"
        continue
    fi
    (cd "$dir";sha256sum *.bin *.raw >SHA256SUMS)
    if [[ -f "$dir/core.raw" ]]; then (cd "$dir"; "$out/corecheck" >core-pairs.csv);fi
    if [[ $name == Bands* ]]; then
        if [[ $name != *Sparse* ]];then (cd "$dir"; "$out/bandcheck" belt.raw >bands.csv);fi
    else
        if [[ $switches == *-TRPObserveStretch* ]]; then
            grep -q 'TRP_OBSERVE_STRETCH contact=1 limit=off' "$dir/run.log"
            (cd "$dir"; "$out/inspect" unconstrained.raw >hits.csv.incomplete && mv hits.csv.incomplete hits.csv)
            continue
        fi
        (cd "$dir"; "$out/inspect" belt.raw >hits.csv.incomplete && mv hits.csv.incomplete hits.csv)
        if [[ $switches == *-TRPStaticFit* || $switches == *-TRPHoldFrames=* ]]; then continue; fi
        .venv-anny/bin/python Automation/shirt-report.py "$dir" >"$dir/report.txt"
    fi
done < "$out/inputs.txt"
[[ ! -e "$out/failed.txt" ]]
