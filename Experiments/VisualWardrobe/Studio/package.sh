#!/usr/bin/env bash
# Package a frozen export, without executing any motions or studies.
set -euo pipefail
cd "$(dirname "$0")/../../.."
source Automation/ue-env.sh
out=$(realpath -e "${1:?directory containing Room/V12.txt}")
studio="$PWD/Experiments/VisualWardrobe/Studio"
test -s "$out/Room/V12.txt"
assets="$PWD/Content/TRPGenerated"
"$UE_ROOT/Engine/Build/BatchFiles/RunUAT.sh" -NoCompileUAT -NoCompile BuildCookRun -project="$PWD/TRP.uproject" \
    -noP4 -unattended -platform=Linux -clientconfig=Development -build -skipbuildeditor \
    -ubtargs="-NoUBA -MaxParallelActions=${TRP_JOBS:-5}" -cook -map=/Engine/Maps/Entry \
    -AdditionalCookerOptions="-COOKDIR=$assets/Fabric -COOKDIR=$assets/MetaHuman/Anny -NEVERCOOKDIR=$assets/MetaHuman/Anny/Generated -nullrhi -SkipZenStore -CoreLimit=7 -NoZenAutoLaunch -ddc=(Local) -LocalDataCachePath=$PWD/DerivedDataCache" \
    -stage -pak -package -archive -archivedirectory="$out" -nodebuginfo
dst="$out/Linux"
test -f "$dst/TRP.sh"
cp "$studio"/{Anny.sh,controls.md} "$dst/"
chmod +x "$dst/"{Anny,TRP}.sh
cp .venv-anny/lib/python*/site-packages/anny/data/mpfb2/LICENSE.md "$dst/MakeHuman.md"
mkdir -p "$dst/Room"
cp -a --reflink=auto "$out/Room/." "$dst/Room/"
