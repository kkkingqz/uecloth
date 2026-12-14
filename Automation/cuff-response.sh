#!/usr/bin/env bash
# Run all combinations on one corrected elbow with the same skin weights.
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/ue-env.sh
source Automation/result-directory.sh
base=$(realpath "$1")
arm=$(realpath "$2")
out=$(trp_result_directory "$PWD/Artifacts/SkinVolume" Anny_A_Moving_Cuff_Travel_Recovery_and_Arm_Resolution)
echo "$out"
(cd "$base"; sha256sum --quiet -c SHA256SUMS)
(cd "$arm"; sha256sum --quiet -c SHA256SUMS)
printf '%s\n' "$base" "$arm" > "$out/source.txt"
sha256sum Binaries/Linux/libUnrealEditor-TRP.so >"$out/module.sha256"
run_trial() {
    local dest=$1
    shift
    timeout --kill-after=12s 300 "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" -game "$@" \
        -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog \
        -stdout -FullStdOutLogOutput -NoLogTimes -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache" \
        "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" > "$dest/run.log" 2>&1
    grep -Eq 'TRP_(SLEEVE|WHOLE)_COMPLETE' "$dest/run.log"
    grep -Fq 'LogExit: Exiting.' "$dest/run.log"
    if grep -m4 -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:|too large dx size)' "$dest/run.log"; then return 1; fi
}
whole() {
    local dir="$out/Depth$1-Slide$2"
    mkdir "$dir"
    cp "$base"/{Anny.trp,Anny.zones,whole.bin,rig.bin,rig.npz,input.txt,regions.bin,regions.txt} "$dir"
    run_trial "$dir" "-TRPFit=$dir/Anny.trp" "-TRPWhole=$dir" -TRPMotion -TRPRegionalDrive -TRPCuffStudy -TRPSubsteps=2 -TRPThickness=.20 "-TRPDepthMM=$1" "-TRPSlideMM=$2" || return 1
    (cd "$dir"; sha256sum *.bin *.raw rig.npz recovery.csv > SHA256SUMS)
}
sparse="$out/ArmResolution"
mkdir "$sparse"
.venv-anny/bin/python - "$arm" "$sparse" <<'PY'
from pathlib import Path
import numpy as np,sys
src,dst=map(Path,sys.argv[1:])
model=(src/'c210-l1-t4.bin').read_bytes()
data=np.frombuffer(model,dtype='<f4',offset=24).reshape(50,24,8)
(dst/'full.bin').write_bytes(model)
(dst/'sparse.bin').write_bytes(np.array([12],'<i4').tobytes()+model[4:24]+data[:29,::2].tobytes()+data[29:].tobytes())
lines=(src/'trials.csv').read_text().splitlines()
template=next(line.split(',') for line in lines if line.startswith('l1-c210-run1,'))
with (dst/'trials.csv').open('w') as f:
    print(lines[0],file=f)
    for rep in range(4):
        for kind in (('full','sparse') if rep%2==0 else ('sparse','full')):
            trial=template.copy()
            trial[:2]=[f'{kind}-{rep}',kind]
            trial[8]=str(int(rep!=0))
            print(','.join(trial),file=f)
PY
run_trial "$sparse" "-TRPSleeve=$sparse"
(cd "$sparse"; sha256sum *.bin *.f32 trials.csv >SHA256SUMS)
for slide in 0 1; do
    jobs=()
    for depth in 0 5 3; do
        if [[ $depth == 0 && $slide == 1 ]]; then continue; fi
        whole "$depth" "$slide" &
        jobs+=("$!")
    done
    for id in "${jobs[@]}"; do wait "$id"; done
done
