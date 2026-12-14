#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/ue-env.sh
source Automation/result-directory.sh
label=TRP_Linux_x64_CubeDrop
if [[ ${1:-} == --plan ]]; then label="${label}_Plan"; fi
out=$(trp_result_directory "$PWD/Artifacts/G0-08" "$label")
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
if (( $# )); then echo 'Usage: package-linux.sh [--plan]' >&2; exit 2; fi
./Automation/build.sh
"$batch/RunUAT.sh" -NoCompileUAT -NoCompile BuildCookRun -project="$PWD/TRP.uproject" \
    -noP4 -unattended -platform=Linux -clientconfig=Development -build -skipbuildeditor \
    -ubtargs="-NoUBA -MaxParallelActions=$jobs" -cook -map=/Engine/Maps/Entry \
    -AdditionalCookerOptions="-nullrhi -SkipZenStore -CoreLimit=7 -NoZenAutoLaunch -ddc=(Local) -LocalDataCachePath=$PWD/DerivedDataCache" \
    -stage -pak -package -archive -archivedirectory="$out" -nodebuginfo \
    2>&1 | tee "$out/package.log"
test -f "$out/Linux/TRP.sh"
chmod +x "$out/Linux/TRP.sh"
cp Automation/check-linux.sh "$out/Linux/check-linux.sh"
cp Automation/run.sh Automation/result-directory.sh Automation/drop-report.py Experiments/G0-05/{config.json,README.md} "$out/Linux/"
{
    git rev-parse HEAD
    git status --short
    cat "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor.version"
    echo
    (cd "$out/Linux" && sha256sum TRP/Binaries/Linux/TRP)
} > "$out/Linux/build-info.txt"
(
    cd "$out"
    env -u LD_LIBRARY_PATH ./Linux/check-linux.sh -nullrhi
    env -u LD_LIBRARY_PATH ./Linux/run.sh G0-05 --nullrhi
    tar --exclude="Linux/TRP/Saved" --exclude="Linux/Engine/Saved" -czf TRP-Linux-x86_64.tar.gz Linux
    sha256sum TRP-Linux-x86_64.tar.gz > TRP-Linux-x86_64.tar.gz.sha256
    sha256sum -c TRP-Linux-x86_64.tar.gz.sha256
)
