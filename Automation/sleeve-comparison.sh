#!/usr/bin/env bash
# Attach another recorded cloth trajectory to a verified Linux sleeve build.
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/result-directory.sh
package=$(realpath "$1")
trial=$(realpath "$2")
base=$(head -1 "$package/motion.txt")
grep -q 'sleeve=41 rows thickness=0.150 substeps=2' "$base/run.log"
grep -q 'sleeve=41 rows thickness=0.200 substeps=4' "$trial/run.log"
(cd "$trial"; sha256sum --quiet -c SHA256SUMS)
cmp "$base/rig.bin" "$trial/rig.bin"
cmp "$base/whole.bin" "$trial/whole.bin"
test "$(stat -c %s "$package/Linux/Anny.motion")" = "$(stat -c %s "$trial/replay/Anny.motion")"
out=$(trp_result_directory "$PWD/Artifacts/Elbow" "TRP_Linux_x64_Anny_A_Elbow_Cuff_Sleeve_Two_and_Four_Substeps")
echo "$out"
cp --reflink=auto -a "$package/Linux" "$out/"
cp Experiments/FittedSleeve/{Anny.sh,README.md} "$out/Linux/"
cp "$trial/replay/Anny.motion" "$out/Linux/FourSteps.motion"
cat "$package/motion.txt" >"$out/motion.txt"
echo "$trial" >>"$out/motion.txt"
(
    cd "$out/Linux"
    {
        basename "$out"
        echo "Comparison package $(git rev-parse HEAD)"
        echo "Base build $(basename "$package")"
        head -2 "$package/Linux/build-info.txt" | tail -1
        sha256sum TRP/Binaries/Linux/TRP Anny.* *.motion links.bin README.md | sort -u
    } >build-info.txt
)
(
    cd "$out"
    for mode in default two cuff fit; do
        args=()
        if [[ $mode != default ]]; then args=("--$mode"); fi
        mkdir "$mode"
        env -u LD_LIBRARY_PATH timeout 120 ./Linux/Anny.sh "${args[@]}" -nullrhi -unattended -stdout -FullStdOutLogOutput \
            "-TRPFitPreview=$PWD/$mode" > "$mode/run.log" 2>&1
        grep -q 'LogExit: Exiting.' "$mode/run.log"
        if grep -m4 -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$mode/run.log"; then exit 1; fi
        if [[ $mode == fit ]]; then
            test "$(grep -c TRP_REGION_ACTIVE "$mode/run.log")" = 4
        else
            test "$(grep -c TRP_REPLAY "$mode/run.log")" = 8
        fi
    done
    tar --exclude="Linux/TRP/Saved" --exclude="Linux/Engine/Saved" -cf - Linux | gzip -1 > TRP-Linux-x86_64.tar.gz
    sha256sum TRP-Linux-x86_64.tar.gz > TRP-Linux-x86_64.tar.gz.sha256
    sha256sum -c TRP-Linux-x86_64.tar.gz.sha256
)
