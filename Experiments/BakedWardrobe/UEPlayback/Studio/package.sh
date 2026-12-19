#!/usr/bin/env bash
# From the checkout. Stage an independent Linux app with only the matrix tracks.
set -euo pipefail
cd "$(dirname "$0")/../../../.."
source Automation/ue-env.sh
src=$(realpath "${1:?UE1.3 Room}")
out=$(realpath "${2:?existing output folder}")
studio="$PWD/Experiments/BakedWardrobe/UEPlayback/Studio"
test -s Content/TRPGenerated/M_SF7.uasset
test -s "$src/bodies.txt"
"$UE_ROOT/Engine/Build/BatchFiles/RunUAT.sh" -NoCompileUAT -NoCompile BuildCookRun -project="$PWD/TRP.uproject" \
    -noP4 -unattended -platform=Linux -clientconfig=Development -build -skipbuildeditor \
    -ubtargs="-NoUBA -MaxParallelActions=${TRP_JOBS:-4}" -cook -map=/Engine/Maps/Entry \
    -AdditionalCookerOptions="-COOKDIR=$PWD/Content/TRPGenerated -nullrhi -SkipZenStore -CoreLimit=7 -NoZenAutoLaunch -ddc=(Local) -LocalDataCachePath=$PWD/DerivedDataCache" \
    -stage -pak -package -archive -archivedirectory="$out" -nodebuginfo
dest="$out/Linux"
test -f "$dest/TRP.sh"
cp "$studio/Anny.sh" "$studio/controls.txt" "$dest/"
chmod +x "$dest/"{Anny,TRP}.sh
cp .venv-anny/lib/python*/site-packages/anny/data/mpfb2/LICENSE.md "$dest/MakeHuman.md"
if [[ ! -d "$dest/Room" ]];then
    cp -rL --reflink=auto "$src" "$dest/Room"
fi
test "$(find "$dest/Room" -name sf7.bin |wc -l)" -eq 15
test "$(find "$dest/Room" -name support.bin |wc -l)" -eq 12
echo "TRP_STUDIO_STAGED $dest"
